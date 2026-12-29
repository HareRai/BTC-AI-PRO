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
