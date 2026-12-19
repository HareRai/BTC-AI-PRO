"""Offline synthetic fixtures. No exchange connections."""

import gzip
import json
import sqlite3
from unittest.mock import MagicMock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app import collector, main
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


def test_resume(db, tmp_path):
    m = MagicMock()
    end = boundary("1m", now())
    t = end - 502 * 60000
    page = [bar(t + x * 60000) for x in range(502)]
    m.get.side_effect = [page[:500], Invalid("failure"), page[499:]]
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
    db.ingest(m, "1m", [r, r], now())
    change = r | dict(close="10")
    m.get.return_value = [r]
    with pytest.raises(Invalid):
        db.ingest(m, "1m", [change], now())
    assert db.recent("1m", now(), 1)[0]["close"] == "9"
    m.get.return_value = [change]
    db.ingest(m, "1m", [change], now())
    assert db.read("SELECT body FROM events WHERE kind='revision'")[0][0]["close"] == "9"
    for bad in [dict(time=t + 1), dict(high="21"), dict(volume="-1"), dict(close="NaN")]:
        with pytest.raises(ValueError):
            candle("1m", r | bad, now(), "test")
    with pytest.raises(Invalid):
        db.download(m, "1m", t + 1, t)


def test_stream_and_api(db, monkeypatch):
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
        with pytest.raises(Invalid):
            send(dataType=SYMBOL + "@kline_" + i, s=SYMBOL, data=[k | dict(v="1")])
        m.return_value = [bar(t - step), bar(t)]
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
    db.ingest(None, "1m", [r], now())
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
    c.publish("price", {}, now() - 20000, "WS")
    c.last_ping = now()
    assert c.item("price")["state"] == "stale"
    assert collector.quality(-6000, 30000) == "stale"
    assert collector.quality(25000, 30000) == "delayed"
    c.publish("price", {}, now(), "WS")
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
