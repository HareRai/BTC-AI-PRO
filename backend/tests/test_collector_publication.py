"""Synthetic concurrency regression; no HTTP, exchange, or database I/O."""

import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import pytest

from app import collector
from app.archive import now
from app.collector import Collector


@pytest.mark.parametrize("older_source,newer_source", [("REST", "WS"), ("WS", "REST")])
def test_concurrent_publication_never_rewinds(monkeypatch, older_source, newer_source):
    c = Collector(MagicMock())
    paused = threading.Event()
    release = threading.Event()
    attempted = threading.Event()
    done = threading.Event()
    stamp = now()

    def controlled_now():
        if threading.current_thread().name.startswith("older"):
            # In the original implementation the timestamp comparison has
            # already passed, but the older assignment has not taken place.
            paused.set()
            assert release.wait(10)
        return stamp

    def write_newer():
        attempted.set()
        try:
            c.publish("price", {"price": "101"}, stamp, newer_source)
        finally:
            done.set()

    monkeypatch.setattr(collector, "now", controlled_now)
    try:
        with (
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="older") as old_pool,
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="newer") as new_pool,
        ):
            older = old_pool.submit(c.publish, "price", {"price": "100"}, stamp - 1, older_source)
            try:
                assert paused.wait(5)
                newer = new_pool.submit(write_newer)
                assert attempted.wait(5)
                # Without synchronization the newer assignment completes while
                # the older assignment is paused. With it, the newer waits.
                done.wait(1)
            finally:
                release.set()
            older.result(timeout=5)
            newer.result(timeout=5)

        result = c.item("price")
        assert result["time"] == stamp
        assert result["data"] == {"price": "101"}
        assert result["source"] == "BingX " + newer_source
        c.publish("price", {"price": "99"}, stamp - 2, older_source)
        assert c.item("price") == result
    finally:
        c.close()


def test_equal_exchange_time_conflict_pauses_until_strictly_later_trade(monkeypatch):
    from app.archive import boundary
    from app.market import STEPS, SYMBOL

    stamp = 1766649645000
    monkeypatch.setattr(collector, "now", lambda: stamp)
    c = Collector(MagicMock())
    c.db.disputed_intervals = lambda: []
    c.state, c.generation, c.last_ping = "connected", 1, stamp
    c.pending.clear()
    c.latest = {i: boundary(i, stamp) for i in STEPS}
    c.forming = {i: dict(source="BingX WS", updated=stamp) for i in STEPS}

    def quote(price, at, source="WS"):
        c.publish("price", dict(symbol=SYMBOL, price=price, time=at), at, source)

    try:
        quote("100.00", stamp)
        original = c.item("price")
        assert c.status()["valid"]
        quote("100", stamp)
        assert c.item("price") == original  # equal numeric price cannot renew receipt
        quote("101", stamp, "REST")
        assert c.item("price") == original  # racing equal-time REST cannot replace WS
        quote("99", stamp)
        assert c.item("price")["data"] == original["data"]
        assert c.item("price")["state"] == "stale"
        assert c.item("price")["reason"] == "quote_order_ambiguity"
        assert not c.status()["valid"]
        assert c.stats["trade_order_conflicts"] == 1
        quote("100", stamp)
        quote("102", stamp - 1)
        quote("102", stamp + 1, "REST")
        assert not c.status()["valid"]
        c.invalidate_socket()
        c.state, c.generation = "connected", 2
        c.pending.clear()
        quote("99", stamp)
        assert not c.status()["valid"]
        assert c.trade_order.ambiguous
        monkeypatch.setattr(collector, "now", lambda: stamp + 2)
        quote("103", stamp + 2)
        assert c.status()["valid"]
        assert c.item("price")["data"]["price"] == "103"
        assert not c.trade_order.ambiguous
        assert c.stats["trade_order_conflicts"] == 1
    finally:
        c.close()


def test_trade_batch_and_conflicting_duplicate_are_fail_closed(monkeypatch):
    import json
    import time

    from app.collector import TOPIC
    from app.market import Invalid, SYMBOL

    c = Collector(MagicMock())
    stamp = int(time.time() * 1000)
    monkeypatch.setattr(collector, "now", lambda: stamp)
    c.acks.add(TOPIC)
    tick = dict(s=SYMBOL, q="1", p="100", T=stamp, t="12345678901234567890")

    def send(*rows):
        c.accept(json.dumps(dict(code=0, dataType=TOPIC, data=rows)))

    try:
        send(tick, tick | dict(p="101", t="12345678901234567891"))
        assert c.item("price")["state"] == "stale"
        assert c.trade_order.ambiguous
        send(tick)
        assert c.stats["duplicates"] == 1
        assert c.item("price")["state"] == "stale"
        with pytest.raises(Invalid, match="conflicting trade ID"):
            send(tick | dict(p="102"))
        assert c.cache["price"]["cached"]
        with pytest.raises(Invalid, match="id"):
            send(tick | dict(t=123))
    finally:
        c.close()
