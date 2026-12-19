"""Explicitly synthetic fixtures; network is never required here."""

import gzip
import json
import time
from unittest.mock import Mock

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app import audit, main, market, stream
from app.market import SYMBOL, Invalid, Market, bars, quote
from app.storage import database

NOW = 1_700_000_040_000
TICK = {"symbol": SYMBOL, "price": "20.1", "time": NOW}
BAR = dict(time=NOW, open="2", close="2", high="3", low="1", volume="0")


@pytest.mark.parametrize(
    "patch",
    [dict(price=x) for x in ("NaN", "Infinity", 0, -1, None, True, "1e999")]
    + [dict(symbol="wrong"), dict(time=NOW + 5001), dict(time=NOW - 15001), dict(time=1.5)],
)
def test_invalid_quote(patch):
    with pytest.raises(Invalid):
        quote(TICK | patch, NOW)


def test_close_and_dedup():
    prev = BAR | dict(time=NOW - 60000)
    out = bars([BAR, prev, prev], "1m", NOW)
    assert [r["closed"] for r in out] == [True, False]


@pytest.mark.parametrize(
    "rows",
    [
        None,
        [],
        [None],
        [BAR | dict(low=3)],
        [BAR | dict(time=NOW - 1)],
        [BAR | dict(volume=-5)],
        [BAR, BAR | dict(close=3)],
        [BAR, BAR | dict(time=NOW - 120000)],
    ],
)
def test_invalid_bars(rows):
    with pytest.raises(Invalid):
        bars(rows, "1m", NOW)


@pytest.mark.parametrize(
    "body", [{"code": 0, "data": []}, {"code": 0, "data": None}, {"code": 123}, {"code": False}, []]
)
def test_bad_response(body):
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    ) as client:
        with pytest.raises(Invalid):
            Market(client).get("price")


def test_retry(monkeypatch):
    monkeypatch.setattr(market.time, "sleep", lambda _: None)
    log = []

    def http(request):
        assert request.url.params["symbol"] == SYMBOL and request.method == "GET"
        if not log:
            raise httpx.ReadTimeout("test")
        if len(log) == 1:
            return httpx.Response(200, json={"code": 100410})
        return httpx.Response(200, json={"code": 0, "data": TICK})

    with httpx.Client(transport=httpx.MockTransport(http)) as client:
        m = Market(client, lambda *r: log.append(r))
        assert m.get("price") == TICK
        assert [r[3] for r in log] == [None, 100410, 0]
        with pytest.raises(KeyError):
            m.get("other")


@pytest.mark.parametrize("http_status,expected", [(403, 1), (429, 3), (418, 1), (503, 3)])
def test_bounded_retries(monkeypatch, http_status, expected):
    monkeypatch.setattr(market.time, "sleep", lambda _: None)
    log = []
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(http_status))
    ) as client:
        m = Market(client, lambda *r: log.append(r))
        with pytest.raises(Invalid):
            m.get("price")
        assert len(log) == expected
        if http_status == 418:
            with pytest.raises(Invalid, match="cooldown"):
                m.get("price")


def test_db_api(tmp_path, monkeypatch):
    monkeypatch.setenv("BTC_DB", str(tmp_path / "fresh.db"))
    monkeypatch.setattr(main, "now", lambda: NOW)
    cfg = Config("alembic.ini")
    engine = database()
    feed = main.Feed()
    m = Mock()
    m.get.return_value = TICK
    with TestClient(main.create_app(feed)) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/ready").status_code == 503
        feed.poll(m, engine)
        assert feed.state == "storage"
        command.upgrade(cfg, "head")
        assert inspect(engine).has_table("feed_health")
        feed.poll(m, engine)
        assert c.get("/ready").status_code == 200
        path = "/api/v1/market/ticker"
        assert c.get(path).json() == quote(TICK, NOW)
        assert c.post(path).status_code == 405
        monkeypatch.setattr(main, "now", lambda: NOW + 15001)
        assert c.get(path).json() == {"detail": "stale"}
        m.get.side_effect = Invalid()
        feed.poll(m, engine)
        assert c.get(path).json() == {"detail": "unavailable"}
        command.downgrade(cfg, "base")
        assert not inspect(engine).has_table("feed_health")
        command.upgrade(cfg, "head")
    engine.dispose()


def test_monitor(tmp_path, monkeypatch):
    monkeypatch.setattr(main.Collector, "socket_loop", lambda self: None)
    monkeypatch.setenv("BTC_DB", str(tmp_path / "test.db"))
    command.upgrade(Config("alembic.ini"), "head")
    monkeypatch.setattr(Market, "get", lambda *args: TICK | dict(time=main.now()))
    with TestClient(main.create_app()) as c:
        for _ in range(50):
            if c.get("/ready").status_code == 200:
                break
            time.sleep(0.01)
        assert c.get("/ready").status_code == 200


def test_stream(monkeypatch):
    trade = json.dumps(
        {"code": 0, "dataType": stream.TOPIC, "data": [{"s": SYMBOL, "T": NOW, "p": "2"}]}
    )
    ack = '{"id":"phase1","code":0}'
    monkeypatch.setattr(stream.time, "time", lambda: NOW / 1000)
    assert stream.decode(gzip.compress(trade.encode())) == "trade"
    for bad in [
        "{}",
        '{"code":0}',
        trade.replace("BTC", "ETH"),
        trade.replace(str(NOW), "0"),
        "bad",
    ]:
        with pytest.raises(ValueError):
            stream.decode(bad)

    class Socket:
        def __init__(self):
            self.sent = []
            self.events = iter([ack, "Ping", trade] * 10)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def send(self, raw):
            self.sent.append(raw)

        def recv(self, timeout):
            return next(self.events)

    socket = Socket()
    dial = Mock(side_effect=[TimeoutError(), socket, socket])
    clock = iter(range(100))
    monkeypatch.setattr(stream.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(stream.time, "sleep", lambda _: None)
    result = stream.run(21, 1, dial)
    assert result["errors"] == 1 and result["drills"] == 1
    assert result["ack"] >= 2 and result["trade"] >= 2
    assert "Pong" in socket.sent


def test_range(monkeypatch):
    m = Mock()
    monkeypatch.setattr(audit, "now", lambda: NOW)
    m.get.return_value = [BAR]
    with pytest.raises(Invalid, match="outside range"):
        audit.page(m, "1m", 1, endTime=NOW - 1)
    with pytest.raises(Invalid, match="page overlap"):
        audit.sample(m, "1m")
    m.get.side_effect = Invalid("empty")
    audit.history(m, "1m", NOW)
    m.get.side_effect = Invalid("missing")
    with pytest.raises(Invalid, match="missing"):
        audit.history(m, "1m", NOW)


def test_audit_matrix(monkeypatch):
    monkeypatch.setattr(audit, "now", lambda: NOW)
    examples = {
        "price": TICK,
        "ticker": dict(
            symbol=SYMBOL,
            lowPrice="1",
            highPrice="3",
            lastPrice="2",
            volume="12",
            quoteVolume="24",
            priceChangePercent="-1",
        ),
        "premiumIndex": dict(
            symbol=SYMBOL,
            markPrice=2,
            indexPrice=2,
            lastFundingRate="-0.0001",
            nextFundingTime=NOW + 9000,
        ),
        "fundingRate": [dict(symbol=SYMBOL, fundingRate=0, fundingTime=NOW)],
        "openInterest": dict(symbol=SYMBOL, time=NOW, openInterest="1"),
        "depth": dict(bids=[[1, 1]], asks=[[2, 2]], T=NOW),
        "trades": [dict(time=NOW, price="2", qty="1")],
        "contracts": [
            dict(
                symbol=SYMBOL,
                asset="BTC",
                currency="USDT",
                status=1,
                quantityPrecision=1,
                pricePrecision=1,
                tradeMinQuantity=".1",
                tradeMinUSDT=1,
            )
        ],
    }
    assert set(examples) == set(market.PATHS) - {"klines"}
    for key, item in examples.items():
        assert audit.check_fields(key, item)
    with pytest.raises(Invalid):
        audit.check_fields("depth", dict(bids=[[2, 2]], asks=[[1, 1]], T=NOW))
    with pytest.raises(Invalid):
        audit.check_fields("openInterest", dict(symbol="other"))
    with pytest.raises(Invalid):
        audit.check_fields("contracts", [examples["contracts"][0] | {"status": 0}])
    with pytest.raises(Invalid):
        audit.check_fields("openInterest", dict(time=NOW, openInterest="1"))


def test_audit_paging(monkeypatch):
    monkeypatch.setattr(audit, "now", lambda: NOW)
    m = Mock()

    def get(name, interval, limit, **kw):
        first = kw.get("startTime", NOW - (limit - 1) * 60000)
        if first < NOW - 86400000:
            raise Invalid("empty")
        return [BAR | {"time": first + n * 60000} for n in range(limit)]

    m.get.side_effect = get
    assert audit.sample(m, "1m") == NOW
    audit.history(m, "1m", NOW)


def test_bad_frames():
    assert stream.decode(b"Ping") == "heartbeat"
    for code in (False, None, 100410):
        with pytest.raises(ValueError):
            stream.decode(json.dumps({"code": code, "id": "phase1"}))
    with pytest.raises(ValueError):
        stream.decode(
            json.dumps({"code": 0, "dataType": stream.TOPIC, "data": [{"T": "bad", "p": True}]})
        )
