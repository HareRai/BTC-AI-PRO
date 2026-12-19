"""OFFLINE. Every bar here is synthetic."""

import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from reference import compare, reference

from app import main
from app.analysis.alignment import combine
from app.analysis.config import DEFAULT as p
from app.analysis.history import decode, matches, validate
from app.analysis.indicators import Series
from app.analysis.regime import classify, evaluate
from app.analysis.service import Cache, Engine, participation
from app.analysis.structure import divergences, structure, zones
from app.archive import boundary, now
from app.collector import Collector
from app.market import STEPS, Invalid
from app.storage import database


def bars(n=260, i="1m", mode="cycle"):
    step = STEPS[i]
    end = boundary(i, now())
    result = []
    for j in range(n):
        t = end - (n - j) * step
        x = round(100 + 9 * math.sin(j / 5) + 4 * math.sin(j / 17) + j / 50, 4)
        x = {"up": 100 + j, "down": 400 - j, "flat": 100, "shock": 155 if j == n - 1 else x}.get(
            mode, x
        )
        w = 0 if mode == "flat" else 1
        result.append(
            dict(
                time=t,
                end=t + step,
                open=str(x),
                close=str(x),
                high=str(x + w),
                low=str(x - w),
                volume=str(0 if mode == "empty" else 100 + j % 17 * 10),
                available=t + step,
                requested=t + step,
                updated=t + step,
                quality="confirmed",
                closed=True,
                interval=i,
                symbol="BTC-USDT",
                source="BingX REST",
            )
        )
    return result


def series(rows):
    s = Series("1m")
    return [s.append(r) for r in rows]


@pytest.mark.parametrize("mode", ["cycle", "up", "down", "flat", "empty", "shock"])
def test_batch(mode):
    rows = bars(mode=mode)
    pts = series(rows)
    compare(pts, reference(rows, 60000))
    assert pts[198]["ema200"] is None and pts[199]["ema200"] is not None
    assert pts[13]["rsi"] is None and pts[12]["atr"] is None
    assert pts[26]["adx"] is None
    r = evaluate("1m", rows, pts, p, {})
    if mode == "flat":
        assert not r["analysis_validity"]
    if mode == "empty":
        assert pts[-1]["vwap"] is None and pts[-1]["rvol"] is None
    if mode in ("up", "down"):
        assert r["trend"]["direction"] == (1 if mode == "up" else -1)
    assert not evaluate("1m", rows[:9], pts[:9], p, {})["analysis_validity"]


def test_decimal_flow():
    rows = bars(16)
    for j, x in enumerate(rows):
        x.update(high="101.2", low="99.3", close="100.1", open="100", volume="1")
        if j % 2:
            x.update(high="101.1", low="99.2", close="100.3")
    assert series(rows)[-1]["mfi"] is None


def test_admission():
    a = bars(4)
    t = a[-1]["end"]
    validate("1m", a, t)
    for rows in ([], a[:-1], a + a[-1:], a[:1] + a[2:]):
        with pytest.raises(Invalid):
            validate("1m", rows, t)
    for change in [
        dict(closed=False),
        dict(quality="disputed"),
        dict(interval="5m"),
        dict(source="WS"),
        dict(volume="-1"),
        dict(open="inf"),
        dict(close="NaN"),
        dict(high="999"),
        dict(available=t + 1),
        dict(requested=t - 1),
    ]:
        with pytest.raises(Invalid):
            validate("1m", a[:-1] + [a[-1] | change], t)
    for key, value in (("volume", -1), ("high", float("inf"))):
        with pytest.raises(ValueError):
            series([a[0] | {key: value}])
    assert not matches("{", 1)
    for state in ("disputed", "missing", "pending"):
        with pytest.raises(Invalid):
            decode([(state, None, t)])
    for change in [dict(weights=(1,)), dict(wing=0), dict(window=1), dict(ema=(9,))]:
        with pytest.raises(ValueError):
            replace(p, **change)


def test_prefix():
    rows = bars()
    pts = series(rows)
    full = structure(rows, pts, p)
    assert {"HH", "HL", "LH", "LL"} <= {x["label"] for x in full["pivots"]}
    assert {"CHoCH", "BOS"} <= {x["type"] for x in full["breaks"]}
    for pivot in full["pivots"]:
        j = pivot["confirmation_index"]
        assert pivot["index"] + 3 == j and pivot["confirmed_at"] == rows[j]["end"]
        assert pivot not in structure(rows[:j], pts[:j], p)["pivots"]
        assert pivot in structure(rows[: j + 1], pts[: j + 1], p)["pivots"]
    for j in (85, 130, 215):
        short = structure(rows[:j], pts[:j], p)
        assert short["pivots"] == [x for x in full["pivots"] if x["confirmation_index"] < j]
        assert short["breaks"] == [x for x in full["breaks"] if x["index"] < j]
        assert all(
            d["confirmed_at"] is None or d["confirmed_at"] <= rows[j - 1]["end"]
            for d in divergences(short, pts[:j], p)
        )
    a = zones("1m", rows, pts, full, p, {"前日": rows[-1], "前周": rows[-1]})
    assert any(x["flips"] for x in a) and any(x["touches"] for x in a)
    assert all(x["low"] < x["high"] and x["strength"] <= 100 for x in a)
    assert len(a) < len(full["pivots"]) + 8
    assert zones("1m", rows[:2], pts[:2], full, p, {}) == []
    pivot = full["pivots"][0]
    j = pivot["confirmation_index"] + 1
    key = pivot["kind"]
    rows[j][key] = pivot["price"] + (10 if key == "high" else -10)
    pts[j]["close"] = pivot["price"]
    assert structure(rows[: j + 1], pts[: j + 1], p)["failed"]


@pytest.mark.parametrize("kind,s", [("high", 1), ("low", -1)])
@pytest.mark.parametrize("hidden", [1, -1])
def test_divergence(kind, s, hidden):
    rows = bars(60)
    pts = series(rows)
    pts[30].update(rsi=55, macd=1, obv=0)
    pts[45].update(rsi=55 - s * hidden * 8, macd=1 - s * hidden, obv=-s * hidden * 500)
    for x in pts[49:]:
        x["close"] = 100 - s * 20
    a = dict(price=100, index=30, time=1, kind=kind, status="已确认")
    b = dict(price=100 + s * hidden * 5, index=45, time=2, kind=kind, status="潜在")
    m = dict(pivots=[a], potential=[b])
    assert {x["status"] for x in divergences(m, pts[:46], p)} == {"潜在"}
    b.update(status="已确认", confirmation_index=48, confirmed_at=rows[48]["end"])
    m.update(pivots=[a, b], potential=[])
    ds = divergences(m, pts, p)
    assert len(ds) == 3 and all(
        x["status"] == "已确认" and x["type"].startswith("常规" if hidden == 1 else "隐藏")
        for x in ds
    )
    pts[-1]["close"] = 100 + s * 20
    assert all(x["status"] == "已失效" for x in divergences(m, pts, p))


def test_cache_and_alignment():
    a = bars()
    c = Cache()
    first, _ = c.get("1m", a[:220], p, {})
    full, s = c.get("1m", a, p, {})
    assert c.counts["appends"] == 1 and s.points == series(a)
    assert full == Cache().get("1m", a, p, {})[0]
    changed = a[:-1] + [a[-1] | dict(volume="999")]
    assert c.get("1m", changed, p, {})[0] != full
    assert c.get("1m", changed[:220], p, {})[0] == first
    assert c.get("1m", a, p, {})[0] != c.get("1m", a, replace(p, rsi=10), {})[0]
    frames = {
        i: full | dict(trend=dict(direction=-1 if i in ("1m", "5m") else 1, label=i)) for i in STEPS
    }
    report = combine(frames, p)
    assert report["direction"] == "周期冲突" and report["short_countertrend"]
    frames["1d"] = dict(analysis_validity=False, risk_warnings=[])
    assert not combine(frames, p)["analysis_validity"]
    for rank, phase, expected in (
        (1, "扩张", "极端波动市场"),
        (0.9, "扩张", "高波动扩张市场"),
        (0.1, "收缩", "低波动收缩市场"),
    ):
        assert classify(dict(adx=10), dict(rank=rank, phase=phase), {}) == expected


@pytest.fixture
def collector(tmp_path, monkeypatch):
    monkeypatch.setenv("BTC_DB", str(tmp_path / "analysis.db"))
    command.upgrade(Config("alembic.ini"), "head")
    db = database()
    c = Collector(db)
    c.status = lambda: dict(state="live", valid=True)
    for i in STEPS:
        a = bars(115, i)
        c.db.ingest(None, i, a, now(), requested=now() - 1, expected_end=a[-1]["end"])
    yield c
    db.dispose()


def test_time_travel(collector):
    c = collector
    e = Engine()
    a = e.run(c)
    assert not a["missing"] and a["analysis_validity"]
    t = a["as_of"]
    assert e.run(c, as_of=t - 1)["missing"] == list(STEPS)
    past = e.run(c, as_of=t)
    assert past["frames"]["1d"]["latest_confirmed_candle_time"] == boundary("1d", t)
    time.sleep(0.01)

    def sql(q):
        with c.db.engine.begin() as conn:
            conn.exec_driver_sql(q)

    sql("INSERT INTO disputed SELECT i,min(t) FROM inventory WHERE i='1m'")
    assert "争议" in Engine().run(c, "1m")["data_quality"]
    sql("DELETE FROM disputed")
    sql("UPDATE market_candles SET close=open,volume='777' WHERE interval='1m'")
    b = e.run(c, "1m")
    assert b["analysis_validity"] and b["input_hash"] != past["frames"]["1m"]["input_hash"]
    assert e.run(c, as_of=t) == past
    sql(
        "DELETE FROM market_candles WHERE interval='1m' AND open_ms=(SELECT min(t) FROM inventory WHERE i='1m')"
    )
    assert not e.run(c, "1m")["analysis_validity"]
    c.status = lambda: dict(valid=False, state="stale")
    assert not e.run(c)["analysis_validity"]


def test_api(collector):
    c = collector
    api = main.create_app(main.Feed())
    api.state.collector = c
    with TestClient(api, base_url="https://test/api/v1/analysis/") as client:
        for k in (
            "multi",
            "config",
            "health",
            "chart",
            "indicators",
            "frame",
            "structure",
            "zones",
            "divergences",
            "regime",
        ):
            r = client.get(k + "?interval=5m")
            assert r.status_code == 200 and r.json()["algorithm_version"] == "0.3.0"
            if k == "chart":
                assert r.json()["series"][-1] == r.json()["indicators"]
        for k in ("frame?interval=2h", "frame?interval=1m&as_of=1", "multi?as_of=1"):
            assert client.get(k).status_code == 422
    e = Engine()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: e.run(c, "5m")["input_hash"], range(8)))
    assert len(set(results)) == 1 and e.metrics()["hits"] == 7
    for j in range(6):
        c.db.save("funding", j, dict(fundingRate=j / 100))
    data = dict(
        trades=[dict(isBuyerMaker=True, qty="2"), dict(isBuyerMaker=False, qty="3")],
        depth=dict(bids=[[1, 2]], asks=[[2, 3]]),
        premiumIndex=dict(lastFundingRate=".001"),
    )
    c.item = lambda k: dict(state="live", data=data[k], time=8, received=9, source="REST")
    r = participation(c)
    assert (
        r["trades"]["delta_btc"] == 1
        and r["depth"]["imbalance"] == -0.2
        and r["premiumIndex"]["z"] < 0
    )
    data["trades"] = [{}]
    assert "trades" in participation(c)["unavailable"]
