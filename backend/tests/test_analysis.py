"""OFFLINE. Every bar here is synthetic."""

import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from reference import compare, reference
from sqlalchemy import event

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
def observation_time():
    return [1797724804000]


@pytest.fixture
def collector(tmp_path, monkeypatch, request):
    monkeypatch.setenv("BTC_DB", str(tmp_path / "analysis.db"))
    command.upgrade(Config("alembic.ini"), "head")
    db = database()
    # Only opt-in tests use a deterministic UTC clock. SQLite retirement
    # triggers must observe the same timeline as the analysis reader.
    if "observation_time" in request.fixturenames:
        clock = request.getfixturevalue("observation_time")
        monkeypatch.setattr(sys.modules[__name__], "now", lambda: clock[0])
        monkeypatch.setattr("app.analysis.history.now", lambda: clock[0])
        monkeypatch.setattr("app.archive.now", lambda: clock[0])

        def stamp(fmt, source):
            assert source == "now" and fmt in ("%s", "%f")
            return (
                str(clock[0] // 1000)
                if fmt == "%s"
                else f"{clock[0] // 1000 % 60:02}.{clock[0] % 1000:03}"
            )

        @event.listens_for(db, "connect")
        def set_clock(conn, record):
            conn.create_function("strftime", 2, stamp)

    c = Collector(db)
    c.status = lambda: dict(state="live", valid=True)
    for i in STEPS:
        a = bars(115, i)
        c.db.ingest(None, i, a, now(), requested=now() - 1, expected_end=a[-1]["end"])
    yield c
    db.dispose()


def test_time_travel(collector, observation_time):
    c = collector
    e = Engine()
    a = e.run(c)
    assert not a["missing"] and a["analysis_validity"]
    t = a["as_of"]
    assert e.run(c, as_of=t - 1)["missing"] == list(STEPS)
    past = e.run(c, as_of=t)
    assert past["frames"]["1d"]["latest_confirmed_candle_time"] == boundary("1d", t)
    clock = observation_time
    clock[0] += 10

    def sql(q):
        with c.db.engine.begin() as conn:
            conn.exec_driver_sql(q)

    sql("INSERT INTO disputed SELECT i,min(t) FROM inventory WHERE i='1m'")
    assert "争议" in Engine().run(c, "1m")["data_quality"]
    clock[0] += 10
    sql("DELETE FROM disputed")
    sql("UPDATE market_candles SET close=open,volume='777' WHERE interval='1m'")
    b = e.run(c, "1m")
    assert b["analysis_validity"] and b["input_hash"] != past["frames"]["1m"]["input_hash"]
    assert e.run(c, as_of=t) == past
    clock[0] += 10
    sql(
        "DELETE FROM market_candles WHERE interval='1m' AND open_ms=(SELECT min(t) FROM inventory WHERE i='1m')"
    )
    assert not e.run(c, "1m")["analysis_validity"]
    c.status = lambda: dict(valid=False, state="stale")
    assert not e.run(c)["analysis_validity"]


def test_minute_rollover_during_recheck(collector, observation_time):
    e = Engine()
    before = e.run(collector, "1m", as_of=None)
    t = before["as_of"]
    assert before["analysis_validity"]
    past = e.run(collector, "1m", as_of=t)
    observation_time[0] += 10
    with collector.db.engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql("INSERT INTO disputed SELECT i,min(t) FROM inventory WHERE i='1m'")
    assert "争议" in e.run(collector, "1m")["data_quality"]
    observation_time[0] = boundary("1m", t) + 60000
    with collector.db.engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql("DELETE FROM disputed")
        sql("UPDATE market_candles SET close=open,volume='777' WHERE interval='1m'")
    after = e.run(collector, "1m")
    assert not after["analysis_validity"]
    assert after["data_quality"] == "最新收盘尚未确认或行情过期"
    assert e.run(collector, "1m", as_of=t) == past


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


@pytest.mark.parametrize("opposed", ["1w", "1d", "4h", "1h", "1m", "5m", "15m"])
def test_pair_conflicts(opposed):
    rows = bars(100)
    base = evaluate("1m", rows, series(rows), p, {})
    frames = {
        k: base | dict(trend={"direction": 1, "label": "上涨"}, trend_strength=80) for k in STEPS
    }
    clear = combine(frames, p)
    assert not clear["conflicts"] and clear["trend_score"] == 80
    frames[opposed]["trend"] = dict(direction=-1, label="下跌")
    a = combine(frames, p)
    assert a["direction"] == "周期冲突" and len(a["conflict_pairs"]) == 7
    for pair in a["conflict_pairs"]:
        votes = pair["votes"]
        assert {x["direction"] for x in votes} == {-1, 1}
        assert all(
            x["interval"] in pair["reason"]
            and x["weight"] == dict(zip(STEPS, p.weights, strict=True))[x["interval"]]
            for x in votes
        )
        assert pair["reason"] in a["summary"]
    if opposed in ("1w", "1d", "4h", "1h"):
        assert a["critical_conflict"] and a["trend_score"] is None
        assert sum(x["kind"] == "关键周期冲突" for x in a["conflict_pairs"]) == 3
    else:
        assert not a["critical_conflict"] and a["trend_score"] == pytest.approx(a["raw_score"] / 2)
    if opposed == "1m":
        assert (
            a["groups"]["短期"] == 1
            and a["short_countertrend"]
            and a["countertrend_periods"] == ["1m"]
        )
    if opposed == "1w":
        assert a["groups"]["宏观"] == 1 and a["raw_score"] == 56
    frames[opposed]["analysis_validity"] = False
    assert not combine(frames, p)["conflicts"]


def test_zone_replay():
    # Synthetic 1-ATR band. Only test a role after its confirmation is observable.
    prices = [
        (102, 101, 103),
        (102, 100, 103),
        (102, 101, 103),
        (98, 97, 99),
        (98, 97, 100),
        (98, 97, 99),
    ]
    rows = [
        dict(time=j * 10, end=j * 10 + 10, available=j * 10 + 10, low=lo, high=hi)
        for j, (_, lo, hi) in enumerate(prices)
    ]
    pts = [dict(close=x, atr=1, rvol=1) for x, _, _ in prices]
    pivot = dict(confirmation_index=0, label="HL", price=100, confirmed_at=10)

    def replay(n):
        return zones("1m", rows[:n], pts[:n], dict(pivots=[pivot], breaks=[]), p, {})[0]

    snapshots = [replay(n) for n in range(1, 7)]
    assert [z["strength"] for z in snapshots] == [10, 25, 25, 0, 45, 45]
    assert [z["type"] for z in snapshots] == ["支撑"] * 3 + ["阻力"] * 3
    assert not snapshots[3]["active"] and snapshots[4]["active"]
    assert snapshots[-1]["role_touches"] == 1
    assert [x["kind"] for x in snapshots[-1]["events"]] == ["touch", "flip", "retest"]
    assert [x["time"] for x in snapshots[-1]["events"]] == [10, 30, 40]
    pts[-1].update(ema21=100.2, atr=3)
    merged = replay(6)
    assert (
        merged["seed_formed_at"] == 10
        and merged["formed_at"] == merged["formed_available_at"] == 60
    )
    assert merged["historical_touches"] >= 2 and merged["touches"] == 0 and merged["strength"] == 20
    assert snapshots[:5] == [replay(n) for n in range(1, 6)]
    rows[0]["available"] = 55
    late = replay(5)
    assert late["formed_available_at"] == 55 and not late["events"] and late["touches"] == 0
    assert late["historical_touches"] >= 2
    rows[0]["available"] = 10
    pts[3]["ema21"] = 100
    assert not replay(4)["active"]


def test_confirmed_references():
    from app.analysis.references import references

    rows = [dict(open=99, close=99) for _ in range(20)]
    pts = [dict(atr=2, close=98) for _ in rows]

    def pivot(k, side, value):
        return dict(
            index=k,
            time=k * 10,
            kind=side,
            price=value,
            confirmation_index=k + 3,
            confirmed_at=(k + 4) * 10,
        )

    swings = [
        pivot(1, "high", 100),
        pivot(6, "low", 90),
        pivot(11, "high", 100.4),
        pivot(16, "low", 90.2),
    ]
    rows[6] = rows[16] = dict(open=91, close=91)

    def replay(n):
        return references(rows[:n], pts[:n], [x for x in swings if x["confirmation_index"] < n])

    assert replay(9)["fibonacci"] is None
    assert replay(14)["liquidity_references"] == []
    a = replay(15)
    z = a["liquidity_references"][0]
    assert z["available_at"] == 150 and z["low"] == pytest.approx(99.95)
    assert [r["price"] for r in a["fibonacci"]["levels"]] == pytest.approx(
        [100.4 - 10.4 * v for v in (0.236, 0.382, 0.5, 0.618, 0.786)]
    )
    b = replay(20)
    assert len(b["liquidity_references"]) == 2 and b["fibonacci"]["levels"][2][
        "price"
    ] == pytest.approx(95.3)
    supply, demand = b["supply_demand"][:2]
    assert (supply["low"], supply["high"], demand["low"], demand["high"]) == (99, 100, 90, 91)
    pts[17]["close"] = 104
    assert not replay(20)["liquidity_references"][0]["active"]
    assert not replay(20)["supply_demand"][0]["active"]
    assert replay(15) == a


@pytest.mark.parametrize("field", ["open", "high", "low", "close", "volume"])
def test_chart_versions(collector, field, monkeypatch):
    # Pin the observation to the fixture window, even across a host minute rollover.
    with collector.db.engine.connect() as conn:
        at = (
            conn.exec_driver_sql(
                "SELECT max(end_ms) FROM market_candles WHERE interval='1m'"
            ).scalar_one()
            + 59999
        )
    monkeypatch.setattr("app.analysis.history.now", lambda: at)
    monkeypatch.setattr("app.archive.now", lambda: at)
    e = Engine()
    c = collector
    a = e.run(c, "1m", plot=True)

    def market():
        return c.db.page("1m", now(), 2, version_window=p.window)[1]["data_version"]

    assert market() == a["data_version"]
    delta = "-0.1" if field == "low" else "+0.1"
    with c.db.engine.begin() as conn:
        conn.exec_driver_sql(
            f"UPDATE market_candles SET {field}={field}{delta} WHERE interval='1m' AND open_ms=(SELECT min(t) FROM inventory WHERE i='1m')"
        )
    assert market() != a["data_version"]
    b = e.run(c, "1m", plot=True)
    assert b["data_version"] == market() and b["input_hash"] != a["input_hash"]
    assert all((v != b["candles"][0][k]) == (k == field) for k, v in a["candles"][0].items())


@pytest.mark.parametrize("reformat", [False, True])
def test_hourly_replay_unchanged_refresh(collector, monkeypatch, reformat):
    """A duplicate REST page must not puncture a previously observed prefix."""
    c = collector
    e = Engine()
    first = e.run(c, "1h", plot=True)
    original = c.db.recent("1h", now(), 115)
    oldest = original[0]
    # The oldest row can disappear without an interior gap being detected.
    # A decimal spelling change is not a change in exchange quantity.
    refresh = (
        oldest | {"volume": oldest["volume"] + ("0" if "." in oldest["volume"] else ".0")}
        if reformat
        else oldest
    )
    at = now()
    c.db.ingest(None, "1h", [refresh], at, "duplicate", requested=at, expected_end=oldest["end"])
    between = now() + 1
    # Observe again strictly AFTER the middle as_of, even on fast machines.
    monkeypatch.setattr("app.analysis.history.now", lambda: between + 10)
    middle = e.run(c, "1h", as_of=between, plot=True)
    after = e.run(c, "1h", plot=True)
    assert [len(f["series"]) for f in (first, middle, after)] == [115, 115, 115]
    for key in ("input_hash", "data_version", "series", "available_at"):
        assert first[key] == middle[key] == after[key]
    assert Engine().run(c, "1h", as_of=between, plot=True) == middle
    assert c.db.recent("1h", now(), 115) == original
    assert c.db.read("SELECT body FROM progress WHERE job='duplicate'")[0]["next"] == oldest["end"]
    with c.db.engine.connect() as conn:
        assert (
            conn.exec_driver_sql("SELECT count(*) FROM analysis_versions WHERE i='1h'").scalar_one()
            == 115
        )


def test_hourly_replay_disputed_original_needs_independent_review(collector):
    from unittest.mock import Mock

    c = collector
    e = Engine()
    baseline = e.run(c, "1h", plot=True)
    original = c.db.recent("1h", now(), 2)[0]
    changed = original | {"volume": "9876"}
    client = Mock()

    def ingest(row, proof):
        def review(name, *, interval, startTime, endTime, limit, _timing):
            assert (name, interval, startTime, endTime, limit) == (
                "klines",
                "1h",
                original["time"],
                original["end"] - 1,
                1,
            )
            assert c.db.disputed_intervals() == ["1h"]
            _timing.update(requested=now(), received=now())
            return [proof]

        client.get.side_effect = review
        at = now()
        c.db.ingest(client, "1h", [row], at, requested=at, expected_end=original["end"])

    with pytest.raises(Invalid, match="unresolved revision"):
        ingest(changed, original)
    c.db.engine.dispose()
    # A refresh identical to the stored OHLCV is not a resolution.
    with pytest.raises(Invalid, match="unresolved revision"):
        ingest(original, changed)
    blocked = Engine().run(c, "1h")
    assert not blocked["analysis_validity"] and blocked["data_quality"] == "争议K线"
    time.sleep(0.01)
    ingest(original, original)
    assert client.get.call_count == 3
    assert not c.db.disputed_intervals()
    restored = e.run(c, "1h", plot=True)
    assert restored["series"] == baseline["series"]
    assert restored["available_at"] > blocked["as_of"]
    assert not e.run(c, "1h", as_of=blocked["as_of"])["analysis_validity"]
    assert len(c.db.read("SELECT body FROM events WHERE kind='resolved'")) == 1


def test_hourly_replay_mixed_refresh(collector):
    c = collector
    e = Engine()
    first = e.run(c, "1h", plot=True)
    old = c.db.recent("1h", now(), 115)
    # A page with one new bar and 115 overlaps must insert only the new bar.
    earlier = old[0] | {"time": old[0]["time"] - STEPS["1h"]}
    at = now()
    c.db.ingest(None, "1h", [earlier, *old], at, requested=at, expected_end=old[-1]["end"])
    after = e.run(c, "1h", plot=True)
    assert len(after["series"]) == 116
    assert after["candles"][1:] == first["candles"]
    assert c.db.recent("1h", now(), 115) == old
    with c.db.engine.connect() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT count(*) FROM analysis_versions WHERE i='1h' AND retired IS NOT NULL"
            ).scalar_one()
            == 0
        )
