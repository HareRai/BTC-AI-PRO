"""Synthetic transport faults; no exchange, network or database access."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app import collector
from app.archive import boundary, candle
from app.collector import TOPICS, Collector
from app.market import STEPS, SYMBOL


@pytest.mark.parametrize(
    "fault",
    [
        "volume",
        "future",
        "early_boundary",
        "shape",
        "disconnect",
        "volume_close_error",
        "unknown_frame",
    ],
)
def test_socket_fault_revokes_live_status_before_transport_close(monkeypatch, fault):
    c = Collector(MagicMock())
    ws = MagicMock()
    dial = MagicMock()
    dial.return_value.__enter__.return_value = ws
    stamp = 1766649600000 - (1000 if fault == "early_boundary" else 30000)
    monkeypatch.setattr(collector, "now", lambda: stamp)
    monkeypatch.setattr(c.db, "disputed_intervals", lambda: [])
    monkeypatch.setattr(collector, "connect", dial)
    monkeypatch.setattr(c.stop, "wait", lambda _: c.stop.set())

    def bar(period, **changes):
        row = dict(T=boundary(period, stamp), o="8", h="10", l="7", c="9", v="20")
        return json.dumps(
            dict(code=0, dataType=SYMBOL + "@kline_" + period, s=SYMBOL, data=[row | changes])
        )

    prefix = [json.dumps(dict(code=0, id=topic)) for topic in TOPICS]
    prefix += ["Ping", *[bar(i) for i in STEPS]]
    bad = {
        "volume": bar("1m", v="19"),
        "future": bar("1m", T=boundary("1m", stamp) + STEPS["1m"]),
        "shape": json.dumps(dict(code=0, dataType=SYMBOL + "@kline_1m", s=SYMBOL, data=[])),
    }
    bad["early_boundary"] = bad["future"]
    bad["volume_close_error"] = bad["volume"]
    bad["unknown_frame"] = "{invalid; raw text must never appear}"
    frames = iter(prefix)
    fault_delivered = False
    after_fault = []
    closing = []
    evidence_at_close = []

    def recv(*, timeout):
        nonlocal fault_delivered
        try:
            return next(frames)
        except StopIteration:
            pass
        if fault_delivered:
            after_fault.append(c.status()["valid"])
            raise TimeoutError("synthetic cleanup")
        fault_delivered = True
        # Model the already independently reconciled same-session status.
        # The real parser has processed every subscription and forming frame.
        c.pending.clear()
        c.latest = {i: boundary(i, stamp) for i in STEPS}
        c.publish("price", dict(symbol=SYMBOL, price="9", time=stamp), stamp, "WS")
        assert c.status()["valid"] is True
        if fault == "disconnect":
            raise TimeoutError("synthetic transport timeout")
        return bad[fault]

    def exit_transport(*_):
        closing.append((c.status()["valid"], c.state, set(c.pending), c.item("price")["state"]))
        evidence_at_close.append(c.disconnect_evidence())
        if fault == "volume_close_error":
            raise OSError("synthetic close handshake masks original exception")
        return False

    ws.recv.side_effect = recv
    dial.return_value.__exit__.side_effect = exit_transport
    try:
        c.socket_loop()
        assert fault_delivered
        assert after_fault == []
        assert closing == [(False, "reconnecting", set(STEPS), "stale")]
        assert c.state == "reconnecting"
        assert c.stats["disconnects"] == 1
        assert c.stats["invalid"] == (0 if fault == "disconnect" else 1)
        category = {
            "volume": "forming_volume_regression",
            "volume_close_error": "forming_volume_regression",
            "future": "market_timestamp",
            "early_boundary": "candle_boundary",
            "shape": "candle_identity_or_shape",
            "disconnect": "transport_timeout",
            "unknown_frame": "frame_json",
        }[fault]
        receipt = dict(
            session=1,
            at=stamp,
            stage="receive" if fault == "disconnect" else "parse",
            category=category,
            subscriptions=9,
            last_ping=stamp,
        )
        if fault in ("volume", "volume_close_error"):
            receipt.update(
                period="1m",
                candle_open=boundary("1m", stamp),
                prior_received=stamp,
                current_received=stamp,
                prior_source="BingX WS",
                prior_volume="20",
                current_volume="19",
            )
        assert evidence_at_close == [receipt]
        assert c.disconnect_evidence() == receipt
        # External reads cannot change retained diagnostic evidence.
        other = c.disconnect_evidence()
        other["category"] = "tampered"
        assert c.disconnect_evidence() == receipt
        # Even a quick reconnection with new bar evidence cannot reuse the
        # previous session's otherwise fresh trade as its live price.
        c.generation += 1
        c.state = "connected"
        c.pending.clear()
        c.last_ping = stamp
        assert not c.status()["valid"]
        c.publish("price", dict(symbol=SYMBOL, price="8", time=stamp - 1), stamp - 1, "REST")
        assert c.item("price")["state"] == "stale"
        assert c.item("price")["time"] == stamp
        c.publish("price", dict(symbol=SYMBOL, price="10", time=stamp), stamp, "WS")
        assert not c.status()["valid"]
        # Equal-time disagreement across generations cannot authorize a new
        # quote; require a genuinely later exchange timestamp.
        monkeypatch.setattr(collector, "now", lambda: stamp + 1)
        c.publish("price", dict(symbol=SYMBOL, price="10", time=stamp + 1), stamp + 1, "WS")
        # New trade and new subscriptions cannot remove a volume incident
        # fence. Non-volume transport recovery keeps its original behavior.
        c.forming_regression = None
        assert c.status()["valid"] is (fault not in ("volume", "volume_close_error"))
        assert c.disconnect_evidence() == receipt
    finally:
        c.close()


@pytest.mark.parametrize("source", ["BingX WS", "BingX REST"])
def test_forming_regression_keeps_source_and_does_not_accept_lower_volume(monkeypatch, source):
    stamp = 1766649645000
    c = Collector(MagicMock())
    c.generation = 1
    c.acks.add(SYMBOL + "@kline_1m")
    opening = boundary("1m", stamp)
    old = dict(time=opening, open="8", high="10", low="7", close="9", volume="20")
    c.forming["1m"] = candle("1m", old, stamp - 500, source)
    current = json.dumps(
        dict(
            code=0,
            dataType=SYMBOL + "@kline_1m",
            s=SYMBOL,
            data=[dict(T=opening, o="8", h="10", l="7", c="9", v="19")],
        )
    )
    monkeypatch.setattr(collector, "now", lambda: stamp)
    try:
        with pytest.raises(collector.Invalid, match="regression") as fault:
            c.accept(current)
        assert c.forming["1m"]["volume"] == "20"
        c.invalidate_socket(fault.value, "parse")
        receipt = c.disconnect_evidence()
        assert receipt is not None
        assert receipt["prior_source"] == source
        assert receipt["period"] == "1m"
        assert receipt["candle_open"] == opening
        assert receipt["prior_received"] == stamp - 500
        assert receipt["current_received"] == stamp
        assert receipt["prior_volume"] == "20" and receipt["current_volume"] == "19"
        assert c.pending == set(STEPS)
        assert c.state == "reconnecting"
    finally:
        c.close()


def test_disconnect_category_never_echoes_untrusted_text():
    for error in (ValueError("arbitrary payload"), collector.Invalid("custom untrusted reason")):
        assert collector.disconnect_category(error, "parse") == "invalid_frame"
    assert (
        collector.disconnect_category(TimeoutError("raw detail"), "receive") == "transport_timeout"
    )
    assert (
        collector.disconnect_category(TimeoutError("raw detail"), "watchdog")
        == "heartbeat_or_ack_timeout"
    )
    assert collector.disconnect_category(OSError("raw detail"), "dial") == "transport_failure"


def reconcile_setup(c, monkeypatch, stamp):
    opening = boundary("1m", stamp)
    row = dict(time=opening, open="8", high="10", low="7", close="9", volume="20")
    monkeypatch.setattr(collector, "now", lambda: stamp)
    monkeypatch.setattr(c.db, "recent", lambda *_: [])
    monkeypatch.setattr(c.db, "fetch", lambda *_, **kw: ([row], stamp, stamp))
    monkeypatch.setattr(c.db, "ingest", MagicMock())
    c.generation = 1
    c.state = "connected"
    c.acks.add(SYMBOL + "@kline_1m")
    return row


def test_rest_forming_cannot_overwrite_newer_websocket_frame(monkeypatch):
    stamp = 1766649645000
    c = Collector(MagicMock())
    row = reconcile_setup(c, monkeypatch, stamp)
    c.forming["1m"] = candle("1m", row, stamp - 30000, "BingX WS")
    original_age = c.age
    paused, release, attempted, done = (threading.Event() for _ in range(4))

    def paused_age(period):
        value = original_age(period)
        paused.set()
        assert release.wait(10)
        return value

    monkeypatch.setattr(c, "age", paused_age)
    ws = json.dumps(
        dict(
            code=0,
            dataType=SYMBOL + "@kline_1m",
            s=SYMBOL,
            data=[dict(T=row["time"], o="8", h="10", l="7", c="9", v="21")],
        )
    )

    def update_ws():
        attempted.set()
        try:
            c.accept(ws)
        finally:
            done.set()

    try:
        with (
            ThreadPoolExecutor(max_workers=1) as rest_pool,
            ThreadPoolExecutor(max_workers=1) as ws_pool,
        ):
            rest = rest_pool.submit(c.reconcile, "1m")
            try:
                assert paused.wait(5)
                newer = ws_pool.submit(update_ws)
                assert attempted.wait(5)
                done.wait(1)
            finally:
                release.set()
            rest.result(timeout=5)
            newer.result(timeout=5)
        assert c.forming["1m"]["source"] == "BingX WS"
        assert c.forming["1m"]["volume"] == "21"
    finally:
        c.close()


def test_old_rest_response_cannot_satisfy_new_session(monkeypatch):
    stamp = 1766649645000
    c = Collector(MagicMock())
    row = reconcile_setup(c, monkeypatch, stamp)

    def fetch(*_, **kw):
        # The new connection opens while the earlier HTTP call is in flight.
        with c.cache_lock:
            c.generation += 1
            c.forming = {}
            c.pending = set(STEPS)
        return [row], stamp, stamp

    monkeypatch.setattr(c.db, "fetch", fetch)
    try:
        c.reconcile("1m")
        assert "1m" not in c.forming
        assert c.pending == set(STEPS)
        assert c.latest["1m"] == boundary("1m", stamp)
    finally:
        c.close()


@pytest.mark.parametrize(
    "failure",
    [None, "mismatch", "early", "wrong_coordinate", "new_generation", "new_incident", "storage"],
)
def test_exact_volume_recovery_requires_fresh_pair_and_generation(monkeypatch, failure):
    opening = 1766649600000
    prior = opening + 15000
    stamp = prior + 300000
    c = Collector(MagicMock())
    c.generation = 2
    c.state = "connected"
    mono = [100.0]
    monkeypatch.setattr(collector, "time", SimpleNamespace(monotonic=lambda: mono[0]))
    monkeypatch.setattr(collector, "now", lambda: stamp)
    c.record_volume_incident("1m", opening, prior)
    mono[0] += 300
    c.pending.clear()
    monkeypatch.setattr(c.db, "disputed_intervals", lambda: [])
    assert c.status()["state"] == "recovering"
    calls = []
    raw = dict(time=opening, open="8", high="10", low="7", close="9", volume="20")

    def fetch(*_, **params):
        calls.append(params)
        assert params == dict(startTime=opening, endTime=opening + 59999, limit=1)
        if len(calls) == 1:
            return [raw], stamp - (1 if failure == "early" else 0), stamp + 100
        second = raw.copy()
        if failure == "mismatch":
            second["volume"] = "19"
        if failure == "wrong_coordinate":
            second["time"] -= 60000
        if failure == "new_generation":
            c.generation += 1
        if failure == "new_incident":
            c.record_volume_incident("1m", opening, prior + 1)
        return [second], stamp + 200, stamp + 300

    monkeypatch.setattr(c.db, "fetch", fetch)
    ingest = MagicMock()
    monkeypatch.setattr(c.db, "ingest", ingest)
    save = MagicMock(side_effect=OSError("disk") if failure == "storage" else None)
    monkeypatch.setattr(c.db, "save", save)
    try:
        if failure in ("mismatch", "early", "wrong_coordinate"):
            with pytest.raises(collector.Invalid):
                c.recover_volume_incident("1m", opening, prior, 2)
            ingest.assert_not_called()
        else:
            assert c.recover_volume_incident("1m", opening, prior, 2) is (failure is None)
        assert len(calls) == (1 if failure == "early" else 2)
        if failure is None:
            assert not c.volume_fence
            assert c.pending == {"1m"}
            assert c.stats["volume_recovered"] == 1
            save.assert_called_once()
        else:
            assert c.volume_fence
        assert not c.status()["valid"]
    finally:
        c.close()


def test_volume_fence_roundtrip_and_cooldown(monkeypatch):
    c = Collector(MagicMock())
    other = Collector(MagicMock())
    opening = 1766649600000
    prior = opening + 15000
    monkeypatch.setattr(collector, "now", lambda: prior + 299999)
    c.record_volume_incident("1m", opening, prior)
    c.record_volume_incident("1m", opening, prior + 1)
    save = MagicMock()
    monkeypatch.setattr(c.db, "save", save)
    fetch = MagicMock()
    monkeypatch.setattr(c.db, "fetch", fetch)
    try:
        assert c.persist_volume_fence()
        other.restore_volume_fence(save.call_args.args[2])
        assert other.volume_fence == {("1m", opening): prior + 1}
        assert not c.recover_volume_incident("1m", opening, prior + 1, 0)
        fetch.assert_not_called()
        other.restore_volume_fence(
            dict(kind="volume_fence_v1", blocked=False, incidents=[["1m", opening + 1, prior]])
        )
        assert other.volume_fence_blocked
    finally:
        c.close()
        other.close()


@pytest.mark.parametrize(
    "mode",
    ["wall_forward", "wall_backward", "newer_incident", "restored", "long_period", "blocked"],
)
def test_volume_quiet_requires_wall_and_monotonic_proof(monkeypatch, mode):
    opening = 1766649600000
    prior = opening + 15000
    clock = [prior]
    mono = [100.0]
    monkeypatch.setattr(collector, "now", lambda: clock[0])
    monkeypatch.setattr(collector, "time", SimpleNamespace(monotonic=lambda: mono[0]))
    c = Collector(MagicMock())
    try:
        if mode == "restored":
            clock[0] += 120000
            c.restore_volume_fence(
                dict(kind="volume_fence_v1", blocked=False, incidents=[["1m", opening, prior]])
            )
            assert c.volume_wait_seconds_locked() == 180
            clock[0] += 180000
            mono[0] += 180
            assert c.volume_wait_seconds_locked() == 0
        elif mode == "long_period":
            period = "1w"
            opening = boundary(period, prior)
            c.record_volume_incident(period, opening, prior)
            clock[0] += 300000
            mono[0] += 300
            assert c.volume_wait_seconds_locked() > 0
            clock[0] = opening + STEPS[period]
            assert c.volume_wait_seconds_locked() == 0
        elif mode == "blocked":
            c.volume_fence_blocked = True
            assert c.volume_wait_seconds_locked() == 30
            mono[0] += 1000000
            clock[0] += 1000000000
            assert c.volume_wait_seconds_locked() == 30
        else:
            c.record_volume_incident("1m", opening, prior)
            assert c.volume_wait_seconds_locked() == 300
            if mode == "wall_forward":
                clock[0] += 600000
                mono[0] += 299.5
                assert c.volume_wait_seconds_locked() == 0.5
                mono[0] += 0.5
                assert c.volume_wait_seconds_locked() == 0
            elif mode == "wall_backward":
                mono[0] += 300
                clock[0] += 299000
                assert c.volume_wait_seconds_locked() == 1
                clock[0] += 1000
                assert c.volume_wait_seconds_locked() == 0
            else:
                clock[0] += 1000
                mono[0] += 1
                c.record_volume_incident("1m", opening, prior + 1000)
                assert c.volume_wait_seconds_locked() == 300
                c.record_volume_incident("1m", opening, prior)
                assert c.volume_wait_seconds_locked() == 300
                clock[0] += 300000
                mono[0] += 300
                assert c.volume_wait_seconds_locked() == 0
    finally:
        c.close()


@pytest.mark.parametrize("blocked", [False, True])
def test_socket_dial_is_suppressed_during_persisted_quarantine(monkeypatch, blocked):
    opening = 1766649600000
    prior = opening + 15000
    mono = [100.0]
    clock = [prior]
    monkeypatch.setattr(collector, "now", lambda: clock[0])
    monkeypatch.setattr(collector, "time", SimpleNamespace(monotonic=lambda: mono[0]))
    c = Collector(MagicMock())
    dial = MagicMock()
    monkeypatch.setattr(collector, "connect", dial)
    c.restore_volume_fence(
        dict(kind="volume_fence_v1", blocked=blocked, incidents=[["1m", opening, prior]])
    )
    waits = []

    def wait(seconds):
        waits.append(seconds)
        assert c.state == "reconnecting"
        assert c.generation == 0
        assert not dial.called
        if blocked or len(waits) == 10:
            c.stop.set()
        clock[0] += round(seconds * 1000)
        mono[0] += seconds

    monkeypatch.setattr(c.stop, "wait", wait)
    try:
        c.socket_loop()
        assert waits == [30.0] * (1 if blocked else 10)
        assert not dial.called
        assert c.volume_fence == {("1m", opening): prior}
    finally:
        c.close()


def test_quarantine_can_dial_once_at_exact_deadline_without_clearing_fence(monkeypatch):
    opening = 1766649600000
    prior = opening + 15000
    clock = [prior]
    mono = [100.0]
    monkeypatch.setattr(collector, "now", lambda: clock[0])
    monkeypatch.setattr(collector, "time", SimpleNamespace(monotonic=lambda: mono[0]))
    c = Collector(MagicMock())
    c.record_volume_incident("1m", opening, prior)
    calls = []

    def wait(seconds):
        clock[0] += round(seconds * 1000)
        mono[0] += seconds

    def dial(*args, **kwargs):
        calls.append((clock[0], mono[0]))
        assert c.volume_fence == {("1m", opening): prior}
        c.stop.set()
        raise TimeoutError("synthetic dial")

    monkeypatch.setattr(c.stop, "wait", wait)
    monkeypatch.setattr(collector, "connect", dial)
    try:
        c.socket_loop()
        assert calls == [(prior + 300000, 400.0)]
    finally:
        c.close()


@pytest.mark.parametrize("period", ["5m", "15m", "30m", "1h"])
@pytest.mark.parametrize(
    "case",
    [
        "early",
        "bad_receipt",
        "missing_tail",
        "wrong_open",
        "mismatch",
        "crossed",
        "too_soon",
        "same",
        "known",
    ],
)
def test_measured_close_requires_settled_independent_tail(monkeypatch, period, case):
    c = Collector(MagicMock())
    end = boundary(period, 1766653200000)
    step = STEPS[period]
    stamp = end + (21999 if case == "early" else 22000)
    monkeypatch.setattr(collector, "now", lambda: stamp)
    c.state = "connected"
    c.generation = 1
    tail = dict(time=end - step, open="8", high="10", low="7", close="9", volume="20")
    forming = tail | dict(time=end)
    monkeypatch.setattr(c.db, "recent", lambda *_: [tail] if case == "known" else [])
    calls = []

    def fetch(*_, **params):
        calls.append(params)
        if len(calls) == 1:
            page = (
                [tail, forming]
                if case != "missing_tail"
                else [tail | dict(time=end - 2 * step)]
            )
            return page, stamp - (1 if case == "bad_receipt" else 0), stamp + 100
        assert params == dict(startTime=end - step, endTime=end - 1, limit=1)
        second = tail.copy()
        if case == "wrong_open":
            second["time"] -= step
        if case == "mismatch":
            second["volume"] = "19"
        if case == "crossed":
            return [second], end + step, end + step + 100
        if case == "too_soon":
            return [second], stamp + 101, stamp + 200
        return [second], stamp + 3500, stamp + 3600

    monkeypatch.setattr(c.db, "fetch", fetch)
    ingest = MagicMock()
    monkeypatch.setattr(c.db, "ingest", ingest)
    try:
        if case == "early":
            c.reconcile(period)
            assert calls == []
            assert period not in c.latest and period in c.pending
            ingest.assert_not_called()
            assert c.retry[period] >= 0
        elif case in (
            "bad_receipt",
            "missing_tail",
            "wrong_open",
            "mismatch",
            "crossed",
            "too_soon",
        ):
            with pytest.raises(collector.Invalid, match="close settlement"):
                c.reconcile(period)
            assert period not in c.latest and period in c.pending
            ingest.assert_not_called()
        else:
            c.reconcile(period)
            assert len(calls) == (1 if case == "known" else 2)
            assert c.latest[period] == end
            ingest.assert_called_once()
    finally:
        c.close()


def test_unmeasured_periods_keep_original_schedule():
    for period in ("1m", "4h", "1d", "1w"):
        assert collector.settlement_wait(period, boundary(period, 1766653200000)) == 0
