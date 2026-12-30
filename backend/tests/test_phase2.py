"""Offline synthetic fixtures. No exchange connections."""

import gzip
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app import archive, collector, main, stream
from app.archive import Archive, boundary, candle, now
from app.collector import TOPIC, TOPICS, Collector
from app.market import STEPS, SYMBOL, Invalid
from app.storage import database


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("BTC_DB", str(tmp_path / "local.db"))
    command.upgrade(Config("alembic.ini"), "0001")
    command.upgrade(Config("alembic.ini"), "head")
    engine = database()
    yield Archive(engine)
    engine.dispose()


def bar(t):
    return dict(time=t, open="8", high="10", low="7", close="9", volume="20")


def timed(*responses):
    answers = iter(responses)

    def get(name, *, _timing, **kwargs):
        _timing.update(requested=now(), received=now())
        result = next(answers)
        if isinstance(result, Exception):
            raise result
        return result

    return get


def seed(db, m, rows):
    at = now()
    return db.ingest(m, "1m", rows, at, requested=at, expected_end=rows[-1]["time"] + 60000)


def test_resume(db, tmp_path):
    m = MagicMock()
    end = boundary("1m", now())
    t = end - 502 * 60000
    page = [bar(t + x * 60000) for x in range(502)]
    m.get.side_effect = timed(page[:500], Invalid("failure"), page[499:])
    with pytest.raises(Invalid):
        db.download(m, "1m", t, end)
    assert db.coverage("1m", t, end)["gaps"] == [[end - 120000, end]]
    result = db.download(m, "1m", t, end)
    assert result["continuous"] == [[t, end]]
    assert db.download(m, "1m", t, end)["count"] == 502
    assert m.get.call_count == 3
    with (
        sqlite3.connect(db.engine.url.database) as source,
        sqlite3.connect(tmp_path / "restore.db") as target,
    ):
        source.backup(target)
        assert target.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        for table in ("candles", "progress", "events"):
            sql = "SELECT * FROM " + table
            assert source.execute(sql).fetchall() == target.execute(sql).fetchall()


def test_revision(db):
    m = MagicMock()
    t = boundary("1m", now()) - 120000
    r = bar(t)
    seed(db, m, [r, r])
    change = r | dict(close="10")
    m.get.side_effect = timed([r])
    with pytest.raises(Invalid):
        seed(db, m, [change])
    assert db.recent("1m", now(), 1) == []
    assert db.read("SELECT body FROM events WHERE kind='conflict'")[0][0]["close"] == "9"
    m.get.side_effect = timed([change])
    seed(db, m, [change])
    assert db.read("SELECT body FROM events WHERE kind='revision'")[0][0]["close"] == "9"
    for bad in [dict(time=t + 1), dict(high="21"), dict(volume="-1"), dict(close="NaN")]:
        with pytest.raises(ValueError):
            candle("1m", r | bad, now(), "test")
    with pytest.raises(Invalid):
        db.download(m, "1m", t + 1, t)


def test_stream_and_api(db, monkeypatch):
    # Synthetic stable close phase for all measured periods; actual timing
    # boundaries and rejected witnesses are tested in test_collector_session.
    clock = [boundary("1m", now()) + 30000]
    monkeypatch.setattr(collector, "now", lambda: clock[0])
    monkeypatch.setattr(archive, "now", lambda: clock[0])
    monkeypatch.setattr(stream, "time", SimpleNamespace(time=lambda: clock[0] / 1000))
    monkeypatch.setitem(globals(), "now", lambda: clock[0])
    c = Collector(db.engine)
    c.ws = MagicMock()
    c.accept(gzip.compress(b"Ping"))
    c.ws.send.assert_called_once_with("Pong")

    def send(**kw):
        c.accept(json.dumps(dict(code=0, **kw)))

    for topic in TOPICS:
        send(id=topic)
    with pytest.raises(Invalid):
        send(id=TOPIC)
    tick = dict(s=SYMBOL, q="1", p="9", T=now(), t="120")
    for _ in range(2):
        send(dataType=TOPIC, data=[tick])
    assert c.stats["trades"] == c.stats["duplicates"] == 1
    for bad in [dict(s="ETH-USDT"), dict(T=now() + 60000), dict(p="-1")]:
        with pytest.raises(ValueError):
            send(dataType=TOPIC, data=[tick | bad])
    c.state = "connected"
    assert c.status()["state"] == "recovering"
    m = MagicMock()
    monkeypatch.setattr(c.rest, "get", m)
    for i, step in STEPS.items():
        t = boundary(i, now())
        k = dict(T=t, o="8", h="10", l="7", c="9", v="20")
        send(dataType=SYMBOL + "@kline_" + i, s=SYMBOL, data=[k])
        page = [bar(t - step), bar(t)]
        if i in collector.MEASURED_SETTLEMENT_PERIODS:
            fixture = timed(page, [bar(t - step)])

            def measured_get(name, *, _timing, fixture=fixture, **params):
                if params.get("limit") == 1:
                    clock[0] += 2500
                return fixture(name, _timing=_timing, **params)

            m.side_effect = measured_get
        else:
            m.side_effect = timed(page)
        c.reconcile(i)
    assert c.status()["valid"]
    api = main.create_app(main.Feed())
    api.state.collector = c
    with TestClient(api, base_url="https://test/api/v1/market/") as client:
        for path in ("quality", "overview", "funding", "depth", "trades", "coverage?interval=1w"):
            assert client.get(path).status_code == 200
        assert client.get("open-interest").json()["data"] is None
        assert client.get("latest?interval=1m").json()["forming"]["closed"] is False
        assert client.get("klines?interval=1m").json()["history"][0]["closed"]
        assert client.get("latest?interval=3m").status_code == 422
        assert client.get("klines?interval=1m&limit=501").status_code == 422
    c.last_ping -= 30000
    assert not c.status()["valid"]
    c.last_ping += 30000
    # Exercise the original eight parser denials after the valid API checks.
    # A rejected frame must now revoke admission immediately; do not pretend
    # this same faulted session can be live merely by reconciling its REST page.
    for i in STEPS:
        k = dict(T=boundary(i, now()), o="8", h="10", l="7", c="9", v="20")
        send(dataType=SYMBOL + "@kline_" + i, s=SYMBOL, data=[k])
        with pytest.raises(Invalid):
            send(dataType=SYMBOL + "@kline_" + i, s=SYMBOL, data=[k | dict(v="1")])
        assert not c.status()["valid"]
    c.observe("", {}, 429, None, 0)
    assert c.status()["state"] == "limited"
    c.close()


def test_reconnect(db, monkeypatch):
    c = Collector(db.engine)
    ws = MagicMock()
    ws.recv.side_effect = ["bad", TimeoutError()]
    dial = MagicMock()
    dial.return_value.__enter__.return_value = ws
    monkeypatch.setattr(collector, "connect", dial)
    monkeypatch.setattr(c.stop, "wait", lambda timeout: c.stop.set())
    c.socket_loop()
    assert ws.send.call_count == 9
    assert c.stats["invalid"] == 1 and c.state == "reconnecting"
    c.close()


def test_bounded_edges(db):
    from app.candle_archive import normalize
    from app.candle_coverage import missing_ranges

    t = boundary("1m", now()) - 300000
    r = bar(t + 60000)
    seed(db, None, [r])
    expected = [[t, t + 60000], [t + 120000, t + 300000]]
    assert db.coverage("1m", t, t + 300000)["gaps"] == expected
    missing = missing_ranges([normalize(r, "1m", now())], "1m", t, t + 240000)
    assert [[a, b + 60000] for a, b in missing] == expected
    with pytest.raises(Invalid):
        missing_ranges([], "1m", t + 1, t + 240000)


def test_snapshot_transaction(db, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    c = Collector(db.engine)
    monkeypatch.setattr(
        c.rest, "get", lambda name: {"symbol": SYMBOL, "time": now(), "price": "42"}
    )
    with db.engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TRIGGER stop_write BEFORE INSERT ON snapshots BEGIN SELECT RAISE(ABORT,'test'); END"
        )
    with pytest.raises(IntegrityError):
        c.snapshot("price")
    assert c.item("price")["state"] == "unavailable"
    c.close()


def test_stale_and_clock(db):
    c = Collector(db.engine)
    c.publish("price", {"price": "9"}, now() - 20000, "WS")
    c.last_ping = now()
    assert c.item("price")["state"] == "stale"
    assert collector.quality(-6000, 30000) == "stale"
    assert collector.quality(25000, 30000) == "delayed"
    c.publish("price", {"price": "9"}, now(), "WS")
    c.cache["price"]["cached"] = True
    assert c.item("price")["state"] == "stale"
    c.close()


def test_bad_gzip_and_limits(db):
    c = Collector(db.engine)
    with pytest.raises((OSError, EOFError)):
        c.accept(b"\x1f\x8bxxx")
    with pytest.raises(Invalid):
        c.accept(gzip.compress(b"x" * 1048577))
    c.close()


@pytest.mark.parametrize("success", [True, False])
def test_crossed_close(db, monkeypatch, success):
    # Synthetic HTTP timing, including a response for an unclosed, obsolete value.
    import httpx

    from app.market import Market

    end = boundary("1m", now())
    row = bar(end - 60000)
    c = Collector(db.engine)
    attempts = []
    clock = [end - 1]

    def transport(request):
        assert "_timing" not in request.url.params
        assert db.coverage("1m")["physical"]["count"] == 0
        attempts.append(clock[0])
        clock[0] += 2
        if len(attempts) == 1:
            data = [row]
        elif success:
            data = [row | dict(close="10")]
        else:
            data = [bar(end - 120000)]
        return httpx.Response(200, json={"code": 0, "data": data})

    monkeypatch.setattr(collector.time, "time_ns", lambda: clock[0] * 1000000)
    monkeypatch.setattr(collector.time, "sleep", lambda _: None)
    c.rest.client.close()
    c.rest = Market(httpx.Client(transport=httpx.MockTransport(transport)))
    try:
        if success:
            c.reconcile("1m")
            saved = db.recent("1m", now(), 1)[0]
            assert (saved["end"], saved["requested"], saved["updated"]) == (end, end + 1, end + 3)
            assert saved["close"] == "10"
        else:
            with pytest.raises(Invalid, match="incomplete page"):
                c.reconcile("1m")
            assert db.coverage("1m")["physical"]["count"] == 0
            assert "1m" not in c.latest and "1m" in c.pending
        assert attempts == [end - 1, end + 1]
        assert db.read("SELECT body FROM events WHERE kind='crossed_close'") == [
            dict(i="1m", requested=end - 1, received=end + 1, end=end)
        ]
    finally:
        c.close()


def test_no_partial_page_or_progress(db):
    end = boundary("1m", now())
    for params in [
        dict(requested=end - 1),
        dict(requested=end, overlap=end - 180000),
        dict(requested=end + 10),
    ]:
        with pytest.raises(Invalid):
            db.ingest(
                None,
                "1m",
                [bar(end - 120000), bar(end - 60000)],
                end + 1,
                "job",
                expected_end=end,
                **params,
            )
    assert not db.recent("1m", now(), 2)
    assert not db.read("SELECT body FROM progress")


def test_quarantine_survives_restart_and_is_scoped(db, monkeypatch):
    m = MagicMock()
    t = boundary("1m", now()) - 180000
    a, b, d = [bar(t + x * 60000) for x in range(3)]
    change = b | dict(close="10")
    seed(db, m, [a, b, d])
    m.get.side_effect = timed(Invalid("offline"))
    with pytest.raises(Invalid):
        seed(db, m, [change])
    assert db.coverage("1m", t, t + 60000)["usable"]
    assert not db.coverage("1m", t + 60000, t + 120000)["usable"]
    db.engine.dispose()
    c = Collector(database())
    monkeypatch.setattr(c, "schedule", lambda: None)
    monkeypatch.setattr(c, "socket_loop", lambda: None)
    assert c.start()
    try:
        app = main.create_app(main.Feed())
        app.state.collector = c
        with TestClient(app, base_url="https://test/api/v1/market/") as api:
            assert api.get("quality").json()["disputedIntervals"] == ["1m"]
            report = api.get("coverage?interval=1m").json()
            assert report["physical"] == dict(count=3, gaps=[], continuous=[[t, t + 180000]])
            assert report["count"] == 2 and report["continuous"] == [
                [t, t + 60000],
                [t + 120000, t + 180000],
            ]
            assert report["gaps"] == [[t + 60000, t + 120000]]
            for endpoint, key in [("klines", "history"), ("latest", "closed")]:
                result = api.get(endpoint + "?interval=1m").json()
                assert result["disputed"] == [t + 60000] and not result["window"]["usable"]
                assert all(row["time"] != t + 60000 for row in result[key])
            result = api.get(f"klines?interval=1m&before={t + 120000}&limit=1").json()
            assert result["history"] == [] and result["next"] == t + 60000
            # Seeing the old value once cannot clear isolation.
            m.get.side_effect = timed([change])
            with pytest.raises(Invalid):
                seed(c.db, m, [b])
            assert c.db.disputed_intervals() == ["1m"]
            m.get.side_effect = timed([b])
            seed(c.db, m, [b])
            assert api.get("coverage?interval=1m").json()["usable"]
            assert api.get("quality").json()["disputedIntervals"] == []
            assert c.db.read("SELECT body FROM events WHERE kind='resolved'")
    finally:
        c.close()
        c.db.engine.dispose()


def test_multi_conflict_review_rollback(db):
    from sqlalchemy.exc import IntegrityError

    t = boundary("1m", now()) - 120000
    old = [bar(t), bar(t + 60000)]
    candidates = [r | dict(close="10") for r in old]
    m = MagicMock()
    seed(db, m, old)
    m.get.side_effect = timed(Invalid("offline"))
    with pytest.raises(Invalid):
        seed(db, m, candidates)
    assert db.coverage("1m")["disputed"] == [t, t + 60000]
    with db.engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TRIGGER stop_progress BEFORE INSERT ON progress BEGIN SELECT RAISE(ABORT,'test'); END"
        )
    m.get.side_effect = timed(candidates, [candidates[0]], [candidates[1]])
    with pytest.raises(IntegrityError):
        db.download(m=m, i="1m", start=t, end=t + 120000)
    assert db.coverage("1m")["disputed"] == [t, t + 60000]
    assert not db.read("SELECT body FROM events WHERE kind='revision'")
    assert not db.read("SELECT body FROM progress")


def test_upgrade_quarantines_legacy_rows_and_rechecks_progress(tmp_path, monkeypatch):
    monkeypatch.setenv("BTC_DB", str(tmp_path / "upgrade.db"))
    config = Config("alembic.ini")
    command.upgrade(config, "0003")
    t = boundary("1m", now()) - 120000
    db = Archive(database())
    with db.engine.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO market_candles
            VALUES ('BingX','BTC-USDT','1m',?,'8','10','7','9','20',1,?,?,'confirmed')""",
            (t, now(), t + 60000),
        )
        db.save("progress", f"1m:{t}", dict(next=t + 60000), c)
    command.upgrade(config, "head")
    assert not db.recent("1m", now(), 1)
    assert db.coverage("1m")["pending"] == [t]
    m = MagicMock()
    m.get.side_effect = timed([bar(t)])
    assert db.download(m, "1m", t, t + 60000)["usable"]
    assert m.get.call_count == 1
    command.downgrade(config, "0003")
    assert db.recent("1m", now(), 1)[0]["time"] == t
    db.engine.dispose()
