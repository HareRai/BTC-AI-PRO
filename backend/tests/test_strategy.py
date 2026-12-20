"""Synthetic offline evidence only. No exchange access or performance inference."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
from decimal import localcontext
from hashlib import sha256

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app import main
from app.analysis.config import DEFAULT as ANALYSIS
from app.archive import boundary
from app.collector import Collector
from app.market import STEPS
from app.storage import database
from app.strategy import api, service
from app.strategy.config import DEFAULT, NAMES, Profile, contract, specification
from app.strategy.engine import build, choose, market_check
from app.strategy.lifecycle import PAUSE, advance, observe
from app.strategy.repository import event, publish, records
from app.strategy.risk import levels, scenario
from app.strategy.service import Scheduler
from app.strategy.signals import admit, detect
from app.strategy.validation import verify

AT = 1797724804000
PARAM = dict(
    capital="20000",
    risk="1",
    cap="150",
    min_rr="1",
    notional="30000",
    leverage="2",
    fee="0.05",
    slip="0.02",
    funding="0.01",
    max_rank="98",
    max_active=2,
    minutes=15,
    shares=[50, 30, 20],
    enabled=NAMES,
)
P = Profile(**PARAM)
RULE = specification(AT)
QUOTE = dict(
    state="live", source="BingX WS", data=dict(symbol="BTC-USDT", price="50000", time=AT), time=AT
)


def sample(j=0, d=1):
    a = dict(
        symbol="BTC-USDT",
        exchange="BingX",
        algorithm_version="0.3.0",
        config_version=ANALYSIS.version,
        mode="正式",
        data_source="BingX REST",
        preview=False,
        as_of=AT,
        analysis_validity=True,
        missing=[],
        critical_conflict=False,
        conflicts=[],
        freshness="live",
        direction="同向",
        frames={},
    )
    x = 50000
    for k, step in STEPS.items():
        end = boundary(k, AT)
        trend = 0 if j == 3 else d
        bars = [
            dict(time=end - step * n, high=x + 100, low=x - 100, close=x, open=x - d * 10)
            for n in range(10, 0, -1)
        ]
        q = dict(
            time=end - step,
            close=x,
            ema9=x - d * 30,
            ema21=x - d * 100,
            ema50=x - d * 300,
            atr=500,
            rvol=1.2 if j == 3 else 2,
            adx=12 if j == 3 else 32,
            plusDI=25 + d * 10,
            minusDI=25 - d * 10,
            superDir=d,
            hist=d * 10,
            rsi=50 - d * 15,
            bbLow=x - 10,
            bbHigh=x + 10,
        )
        m = dict(direction=trend, state="测试", failed=[], breaks=[], fibonacci=None)
        event = dict(
            time=end - step,
            confirmed_at=AT,
            price=x - 150 * d,
            volume_confirmed=True,
            direction=d,
            type="BOS",
        )
        if j == 0 and k == "1h" or j == 2 and k == "15m":
            m["breaks"] = [event]
        if j == 4:
            if k == "15m":
                m["failed"] = [dict(event, direction=-d, time=end - 2 * step)]
            if k == "5m":
                m["breaks"] = [dict(event, type="CHoCH")]
        if j == 1:
            m["fibonacci"] = dict(
                available_at=AT, prices=[x - 100 * d, x + 100 * d], levels=[dict(price=x)]
            )

        def zone(side):
            center = x - side * (250 if side == d else 4000)
            return dict(
                active=True,
                low=center - 50,
                high=center + 50,
                center=center,
                formed_available_at=AT - 1000,
                available_at=AT,
                role_touches=2,
            )

        a["frames"][k] = dict(
            symbol="BTC-USDT",
            algorithm_version="0.3.0",
            config_version=ANALYSIS.version,
            mode="正式",
            data_source="BingX REST",
            timeframe=k,
            analysis_validity=True,
            preview=False,
            as_of=AT,
            data_quality="已确认连续",
            latest_confirmed_candle_time=end,
            available_at=AT,
            data_version=k,
            input_hash=k,
            candles=bars,
            indicators=q,
            series=[dict(q, rvol=0.6, hist=d * 5, rsi=q["rsi"] - d)] * 9 + [q],
            trend=dict(direction=trend, label="测试", stack=trend),
            trend_strength=60,
            market_regime="测试",
            volatility=dict(rank=0.4, phase="平稳", level="正常波动"),
            market_structure=m,
            support_zones=[zone(1)],
            resistance_zones=[zone(-1)],
            divergences=[
                dict(
                    indicator="rsi",
                    type="底背离" if d > 0 else "顶背离",
                    confirmed_at=AT,
                    time=end - step,
                    status="已确认",
                )
            ],
        )
    return a


def ticket(j=0, d=1):
    a = sample(j, d)
    s = next(x for x in detect(a) if x["name"] == NAMES[j])
    return build(a, s, QUOTE, RULE, AT, P, DEFAULT, {})


@pytest.mark.parametrize("j", range(6))
@pytest.mark.parametrize("d", [1, -1])
def test_six(j, d):
    t = ticket(j, d)
    assert t == ticket(j, d) and t["side"] == d and 0 < t["score"]["total"] <= 100
    assert sum(r["weight"] for r in t["score"]["parts"]) == 100
    assert t["expires"] == AT - 4000 + DEFAULT.ttl[j] * 60000
    assert advance(t, "等待入场", t["expires"], None, None) == "已过期"
    assert advance(t, "等待入场", AT, 100, 99999) == "已失效"
    assert replace(DEFAULT, adx=26).version != t["config"]
    a = sample(j, d)
    s = next(x for x in detect(a) if x["name"] == NAMES[j])

    def decision(p=P):
        return choose(a, [s], QUOTE, RULE, AT, p, DEFAULT, {})

    assert not decision(Profile(**(PARAM | dict(cap="0.01"))))[0]
    assert not decision(Profile(**(PARAM | dict(min_rr="4"))))[0]
    assert not decision(Profile(**(PARAM | dict(max_rank="20"))))[0]
    assert not decision(None)[0]
    a["critical_conflict"] = True
    assert not decision()[0]
    a["critical_conflict"] = False
    m = a["frames"]["15m"]
    m["volatility"]["rank"] = 1
    assert not decision()[0]
    m["volatility"]["rank"] = 0.5
    m["support_zones"][0]["available_at"] = AT + 1
    assert not decision()[0]
    m["support_zones"][0]["available_at"] = AT
    a["frames"]["5m"]["candles"][-1]["open"] = 50000
    assert not decision()[0]
    assert not choose(a, detect(a), QUOTE, RULE, AT, P, DEFAULT, {})[0]
    m["indicators"]["atr"] = None
    assert not decision()[0]
    a = sample(j, d)
    f = a["frames"]
    if j == 0:
        f["4h"]["trend"]["direction"] = 0
    if j == 1:
        f["15m"]["market_structure"]["fibonacci"]["available_at"] = AT + 1
    if j == 2:
        f["15m"]["market_structure"]["breaks"][0]["confirmed_at"] = AT + 1
    if j == 3:
        f["15m"]["volatility"]["phase"] = "扩张"
    if j == 4:
        f["15m"]["divergences"][0]["status"] = "潜在"
    if j == 5:
        f["1m"]["trend"]["direction"] = -d
    assert not decision()[0]


@pytest.mark.parametrize("d", [1, -1])
def test_independent_costs(d):
    t = ticket(0, d)
    r = t["risk"]
    # Independent cash flows at manually derived entry, exit and stop prices.
    e = D(50000 + 50 * d)
    stop = D(50000 - 500 * d)
    assert t["plan"]["entry"] == e and t["plan"]["stop"] == stop
    with localcontext() as c:
        c.prec = 50
        paid = e * (10000 + 2 * d) / 10000

        def cash(x):
            exit = x * (10000 - 2 * d) / 10000
            return exit * (d - D("0.0005")) - paid * (d + D("0.0006"))

        unit = -cash(stop)
        qty = (D(1500000) // unit) / 10000
        assert (
            r["quantity"] == qty
            and r["stop_loss"] == qty * unit <= 150 < (qty + D("0.0001")) * unit
        )
        for j, m in enumerate(map(D, ["1.5", "2.25", "3"])):
            target = e + 550 * d * m
            assert t["plan"]["targets"][j] == target
            out = r["outcomes"][j]
            assert (
                out["gross_rr"] == m
                and out["net_rr"] == cash(target) / unit
                and out["full_net"] == qty * cash(target)
            )
        for field in ("net_rr", "entry_fee", "quantity", "net", "exit_slippage", "partial_net"):
            bad = deepcopy(r)
            bad["outcomes"][0][field] += D("0.001")
            with pytest.raises(ValueError):
                verify(t["plan"], d, bad, P)
        for field in ("quantity", "notional", "combined", "stop_loss"):
            with pytest.raises(ValueError):
                verify(t["plan"], d, dict(r, **{field: 99999}), P)
        for change in (
            dict(stop=e),
            dict(entry=e - d * 100),
            dict(targets=[e] * 3),
            dict(high=e + D(".01")),
        ):
            with pytest.raises(ValueError):
                verify(t["plan"] | change, d, r, P)
    small = Profile(**(PARAM | dict(notional=10)))
    with pytest.raises(ValueError, match="分批"):
        scenario(t["plan"], d, small)
    with pytest.raises(ValueError):
        scenario(t["plan"] | dict(stop=e), d, P)


@pytest.mark.parametrize(
    "bad",
    [
        dict(capital=0),
        dict(risk="NaN"),
        dict(risk=101),
        dict(fee=0),
        dict(shares=[0, 50, 50]),
        dict(slip=-1),
        dict(funding=None),
        dict(enabled=["unknown"]),
        dict(limit=1),
        dict(cap="Infinity"),
        dict(leverage=0),
        dict(risk="0.000000001"),
    ],
)
def test_profile(bad):
    with pytest.raises(ValueError):
        Profile(**(PARAM | bad))


def test_blocks():
    a = sample()
    assert not admit(a, AT)
    assert admit(dict(a, preview=True), AT)
    assert admit(dict(a, frames={}), AT)
    assert admit(a, AT + 60000)
    assert admit(a, AT - 1)
    for r in (None, dict(RULE, tick="1"), dict(RULE, checked=0)):
        with pytest.raises(ValueError):
            market_check(a, QUOTE, r, AT, DEFAULT)
    for q in (
        dict(QUOTE, time=AT - 12000),
        dict(QUOTE, source="REST"),
        dict(QUOTE, data=dict(symbol="BTC-USDT", price="NaN")),
    ):
        with pytest.raises(ValueError):
            market_check(a, q, RULE, AT, DEFAULT)
    assert not choose(a, [], QUOTE, RULE, AT, P, DEFAULT, {})[0]
    s = detect(a)[0]
    assert not choose(a, [s, dict(s, side=-1)], QUOTE, RULE, AT, P, DEFAULT, {})[0]
    assert not choose(
        a, [s], dict(QUOTE, data=dict(symbol="BTC-USDT", price=51000)), RULE, AT, P, DEFAULT, {}
    )[0]
    for change in [
        dict(edge=51000),
        dict(room=50010),
        dict(edge=40000),
        dict(anchor=100, edge=-100),
    ]:
        with pytest.raises(ValueError):
            levels(s | change, DEFAULT)
    with pytest.raises(ValueError):
        replace(DEFAULT, weights=(90,))
    for k in ("1h", "1w", "4h", "5m"):
        b = sample()
        b["frames"][k]["data_quality"] = "争议K线"
        assert admit(b, AT)
    a["frames"]["1w"]["trend"]["direction"] = -1
    assert admit(a, AT) == "关键周期冲突"


def test_life():
    for d in (1, -1):
        t = ticket(0, d)
        assert advance(t, "等待入场", AT, None, None) == PAUSE
        assert advance(t, PAUSE, AT, 50000, 50000) == "事件顺序不确定"
        assert advance(t, "已失效", AT, 50000, 50000) == "已失效"
        assert advance(t, "等待入场", AT, 50000, 50000) == "已进入区间"
        assert advance(t, "已进入区间", AT, 50000, 50000) == "已进入区间"
        bar = dict(open=50000 - d, close=50000, time=AT, hist=d, rvol=2, trend=d)
        assert (
            advance(dict(t, entered=AT), "已进入区间", AT + 300000, 50000, 50000, bar)
            == "入场条件满足"
        )
        assert advance(t, "入场条件满足", AT, 45000, 55000) == "事件顺序不确定"
        stop = t["plan"]["stop"]
        assert advance(t, "入场条件满足", AT, stop, stop) == "触及止损"
        state = "入场条件满足"
        for j, x in enumerate(t["plan"]["targets"], 1):
            state = advance(t, state, AT, x, x)
            assert state == f"触及TP{j}"


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.setenv("BTC_DB", str(tmp_path / "test.db"))
    command.upgrade(Config("alembic.ini"), "head")
    c = Collector(database())
    c.state = "connected"
    c.status = lambda: dict(valid=True, session=1, state="live")
    c.item = lambda k: QUOTE if k == "price" else dict(state="stale")
    s = Scheduler(c)
    s.contract = RULE
    s.engine.run = lambda *args, **kw: sample()
    s.configure(P)
    monkeypatch.setattr(service, "now", lambda: AT)
    monkeypatch.setattr(api, "now", lambda: AT)
    yield s
    c.close()
    c.db.engine.dispose()


def test_archive(runner, tmp_path):
    s = runner
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda n: s.tick(), range(8)))
    assert s.summary()["ready"]
    with s.db.begin() as conn:
        sql = conn.exec_driver_sql
        rows = records(sql, AT)
        assert len(rows) == 1 and rows[0]["state"] == "已进入区间"
        old = rows[0]["snapshot"]
        assert publish(sql, ticket(), [], P, AT)
        assert publish(sql, dict(ticket(), signal=AT), rows, P, AT)
        assert publish(sql, dict(ticket(), signal=AT), rows * 2, P, AT)
        new = dict(ticket(), signal=AT)
        new["plan"]["low"] = D(60000)
        assert "累计" in publish(sql, new, rows, P, AT)
        for cmd in (
            "DELETE FROM strategy_ticket",
            "UPDATE strategy_ticket SET body='{}'",
            "DELETE FROM strategy_event",
            "INSERT OR REPLACE INTO strategy_ticket SELECT * FROM strategy_ticket",
            "INSERT OR REPLACE INTO strategy_event SELECT * FROM strategy_event",
        ):
            with pytest.raises(IntegrityError):
                sql(cmd)
        assert len(records(sql, AT, key=old["id"])) == 1
    with pytest.raises(RuntimeError):
        with s.db.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO strategy_event(ticket,at,state,note) VALUES(?,?,?,?)",
                (old["id"], AT, "错误", "回滚"),
            )
            raise RuntimeError
    src = sqlite3.connect(s.db.url.database)
    copy = sqlite3.connect(tmp_path / "copy.db")
    src.backup(copy)
    assert json.loads(copy.execute("SELECT body FROM strategy_ticket").fetchone()[0]) == old
    assert copy.execute("SELECT count(*) FROM strategy_event").fetchone()[0] == 2
    src.close()
    copy.close()
    restart = Scheduler(s.c)
    restart.contract = RULE
    restart.engine = s.engine
    restart.tick()
    with s.db.connect() as conn:
        rows = records(conn.exec_driver_sql, AT)
        assert rows[0]["state"] == PAUSE and rows[0]["snapshot"] == old
    restart.configure(P)
    restart.tick()
    with s.db.connect() as conn:
        assert records(conn.exec_driver_sql, AT)[0]["state"] == "已失效"
    assert restart.stats["published"] == 0


def test_version_race(runner, monkeypatch):
    s = runner

    def race(*args, **kw):
        with s.db.begin() as conn:
            conn.exec_driver_sql("INSERT INTO analysis_dirty VALUES ('1h',1)")
        return sample()

    s.engine.run = race
    s.tick()
    assert not s.summary()["ready"] and "版本竞争" in s.reasons[0]
    with s.db.begin() as conn:
        conn.exec_driver_sql("DELETE FROM analysis_dirty")
    s.engine.run = lambda *a, **k: sample()
    q = iter([QUOTE, dict(QUOTE, data={})])
    s.c.item = lambda k: next(q) if k == "price" else dict(state="stale")
    s.tick()
    assert s.stats["races"] == 1
    with s.db.connect() as conn:
        assert not records(conn.exec_driver_sql, AT)
    s.c.item = lambda k: QUOTE if k == "price" else dict(state="stale")
    s.tick()
    assert s.stats["published"] == 1
    with s.db.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO analysis_versions(i,t,state,retired) VALUES('1h',10,'disputed',1)"
        )
    s.tick()
    with s.db.connect() as conn:
        assert records(conn.exec_driver_sql, AT)[0]["state"] == "已失效"
    s.key = None
    s.engine.run = lambda *a, **k: dict(sample(), preview=True)
    s.tick()
    assert not s.summary()["ready"]
    s.c.status = lambda: dict(state="stale", valid=False, session=1)
    s.tick()
    assert not s.summary()["ready"]


def test_pause(runner):
    s = runner
    s.tick()
    s.c.status = lambda: dict(state="stale", valid=False, session=2)
    s.tick()
    s.c.status = lambda: dict(state="live", valid=True, session=2)
    s.tick()
    with s.db.connect() as c:
        assert records(c.exec_driver_sql, AT)[0]["state"] == "事件顺序不确定"


def test_contract(runner):
    r = dict(
        symbol="BTC-USDT",
        asset="BTC",
        currency="USDT",
        pricePrecision=1,
        quantityPrecision=4,
        status=1,
        size="0.0001",
        tradeMinQuantity=0.0001,
        tradeMinUSDT=2,
        offTime=0,
        maintainTime=0,
    )
    assert contract([r], AT) == RULE
    for x in ([], [dict(r, asset="ETH")], [dict(r, tradeMinUSDT=3)]):
        with pytest.raises(ValueError):
            contract(x, AT)
    s = runner
    s.c.rest.get = lambda _: [r]
    original = s.tick

    def once():
        original()
        s.stop.set()

    s.tick = once
    s.start()
    assert s.stop.wait(3)
    s.close()
    assert s.stats["published"] == 1


def test_api(runner, monkeypatch):
    s = runner
    app = main.create_app(main.Feed())
    base = "/api/v1/strategies/"
    client = TestClient(app)
    api.requests.clear()
    assert client.get(base + "health").status_code == 503
    app.state.strategies = s
    assert client.get(base + "health").status_code == 200
    assert not client.get(base + "config").json()["execution"]
    assert client.get(base + "current").status_code == 403
    key = sha256(b"test-only").hexdigest()
    monkeypatch.setenv("BTC_PRIVATE_OWNER_SHA256", sha256(key.encode()).hexdigest())
    client.headers["Authorization"] = "Bearer " + key
    assert client.post(base + "preflight", json=PARAM).json()["budget"] == "150"
    assert client.post(base + "profile", json=PARAM).status_code == 200
    assert (
        client.post(
            base + "profile", json=PARAM | dict(capital="private", publish=True)
        ).status_code
        == 422
    )
    assert client.post(base + "profile", content=b"x" * 4100).status_code == 413
    assert client.post(base + "sizing", json=PARAM).status_code == 409
    s.tick()
    out = client.get(base + "current").json()
    assert len(out["active"]) == 1 and "capital" not in json.dumps(out)
    assert client.post(base + "sizing", json=PARAM).json()["estimate"]
    assert client.get(base + "history?limit=31").status_code == 422
    page = client.get(base + "history?limit=1").json()
    assert not client.get(base + "history?before=" + str(page["cursor"])).json()["rows"]
    assert client.get(base + "history/bad").status_code == 404
    assert client.get(base + "history/" + page["rows"][0]["snapshot"]["id"]).json()["events"]
    assert not client.post(base + "clear").json()["configured"]
    api.requests.extend([api.monotonic()] * 120)
    assert client.get(base + "health").status_code == 429
    api.requests.clear()


def test_final_guard_even_at_full_score():
    from app.strategy.validation import publication

    a = sample()
    t = ticket()
    t["score"]["total"] = 100
    for change in (
        dict(versions={}),
        dict(expires=AT),
        dict(side=-1),
        dict(symbol="ETH-USDT"),
        dict(status="已失效"),
        dict(contract=None),
        dict(market_time=0),
        dict(config="old"),
        dict(risk=t["risk"] | dict(quantity=D(10))),
    ):
        with pytest.raises(ValueError):
            publication(t | change, detect(a), a, P, DEFAULT, AT, QUOTE, RULE)
    for arg in [None, Profile(**(PARAM | dict(cap="0.001")))]:
        with pytest.raises(ValueError):
            publication(t, detect(a), a, arg, DEFAULT, AT, QUOTE, RULE)
    with pytest.raises(ValueError):
        publication(t, detect(a), dict(a, critical_conflict=True), P, DEFAULT, AT, QUOTE, RULE)
    with pytest.raises(ValueError):
        build(a, detect(a)[0], dict(QUOTE, time=AT - 5000), RULE, AT, P, DEFAULT, {})
    with pytest.raises(ValueError):
        market_check(a, QUOTE, None, AT, DEFAULT)


@pytest.mark.parametrize(
    "fault",
    [
        "quote-stale",
        "disconnected",
        "disputed",
        "indicator",
        "critical",
        "forming",
        "version",
        "false-confirmation",
        "reversed-stop",
        "reversed-target",
        "rr",
        "budget",
        "step",
        "cost",
        "expired",
        "opposite",
        "price-spike",
        "volatility",
        "nonfinite",
        "profile",
        "contract",
        "user-volatility",
        "missed-bar",
        "future-pivot",
        "future-availability",
        "profile-fee",
        "risk-limits",
        "fake-contract",
        "future-quote",
    ],
)
def test_publication_faults_at_100(fault):
    from app.strategy.validation import publication

    a = sample()
    t = ticket()
    t["score"]["total"] = 100
    f = a["frames"]["1h"]
    profile = P
    signals = detect(a)
    quote = deepcopy(QUOTE)
    rule = RULE
    if fault == "quote-stale":
        quote["time"] -= 20000
    elif fault == "disconnected":
        a["freshness"] = "recovering"
    elif fault == "disputed":
        f["data_quality"] = "争议K线"
    elif fault == "indicator":
        f["indicators"]["adx"] = None
    elif fault == "critical":
        a["critical_conflict"] = True
    elif fault == "forming":
        f["preview"] = True
    elif fault == "version":
        f["data_version"] = "new"
    elif fault == "false-confirmation":
        signals[0]["confirmed"] = False
    elif fault == "reversed-stop":
        t["plan"]["stop"] = D(80000)
    elif fault == "reversed-target":
        t["plan"]["targets"].reverse()
    elif fault == "rr":
        profile = Profile(**(PARAM | dict(min_rr=20)))
    elif fault == "budget":
        profile = Profile(**(PARAM | dict(cap=1)))
    elif fault == "step":
        t["risk"]["quantity"] += D(".00001")
    elif fault == "cost":
        t["risk"]["funding_pct"] = None
    elif fault == "expired":
        t["expires"] = AT - 1
    elif fault == "opposite":
        signals.append(dict(signals[0], side=-1))
    elif fault == "price-spike":
        t["price"] = D(90000)
        quote["data"]["price"] = "90000"
    elif fault == "volatility":
        f["volatility"]["rank"] = 0.99
    elif fault == "nonfinite":
        t["price"] = D("NaN")
    elif fault == "profile":
        profile = None
    elif fault == "contract":
        rule = None
    elif fault == "user-volatility":
        profile = Profile(**(PARAM | dict(max_rank=10)))
    elif fault == "missed-bar":
        f["candles"].pop(-3)
    elif fault == "future-pivot":
        f["market_structure"]["pivots"] = [dict(time=AT, confirmed_at=AT + 1)]
    elif fault == "future-availability":
        f["available_at"] = AT + 1
    elif fault == "profile-fee":
        profile = Profile(**(PARAM | dict(fee="0.01")))
    elif fault == "risk-limits":
        profile = Profile(**(PARAM | dict(notional="100")))
    elif fault == "fake-contract":
        rule = t["contract"] = dict(RULE, step="0.001")
    elif fault == "future-quote":
        quote["time"] = t["market_time"] = AT + 1
    with pytest.raises(ValueError):
        publication(t, signals, a, profile, DEFAULT, AT, quote, rule)


def test_lifecycle_unfavorable_departure():
    t = ticket()
    assert advance(t, "已进入区间", AT, 50251, 50251) == "已失效"
    bar = dict(open=49999, close=50000, time=AT, hist=2, rvol=2, trend=1)
    assert advance(dict(t, entered=AT), "已进入区间", AT + 300000, 50060, 50060, bar) == "等待入场"


@pytest.mark.parametrize("d", [1, -1])
def test_observe_combines_minute_and_quote(d):
    t = ticket(0, d)
    p = t["plan"]
    entry, stop, target = p["entry"], p["stop"], p["targets"][0]
    at = AT + 120000
    updated = AT + 1

    def minute(a, b):
        return dict(time=AT + 60000, low=min(a, b), high=max(a, b))

    state = "入场条件满足"
    assert observe(t, state, at, stop, None, minute(entry, target), updated) == "事件顺序不确定"
    assert observe(t, state, at, target, None, minute(entry, stop), updated) == "事件顺序不确定"
    assert observe(t, state, at, entry, None, minute(entry, target), updated) == "触及TP1"
    assert observe(t, state, at, entry, None, minute(entry, stop), updated) == "触及止损"
    old = dict(minute(entry, target), time=AT)
    assert observe(t, state, at, stop, None, old, updated) == "触及止损"
    assert observe(t, state, at, entry, None, old, updated) == state


def test_monitor_preserves_conflicting_evidence(runner):
    s = runner
    s.tick()
    with s.db.begin() as conn:
        sql = conn.exec_driver_sql
        t = records(sql, AT)[0]["snapshot"]
        event(sql, t["id"], AT + 1, "入场条件满足", "合成测试")
        p = t["plan"]
        s.analysis["frames"]["1m"]["candles"][-1].update(
            time=AT + 60000, low=50000, high=float(p["targets"][0])
        )
        q = dict(QUOTE, data=dict(QUOTE["data"], price=p["stop"]))
        s.monitor(sql, AT + 120000, True, q, [], None)
        assert records(sql, AT + 120000)[0]["state"] == "事件顺序不确定"


@pytest.mark.parametrize("side", [1, -1])
def test_normal_close_reversal(runner, monkeypatch, side):
    from check_phase4_guards import quote, window

    s = runner
    clock = AT - 6000
    previous = window(clock, side)
    current = window(AT, -side)
    current["frames"]["5m"]["indicators"]["rvol"] = 0.8
    assert not admit(current, AT) and not current["critical_conflict"]
    for k in ("4h", "1h"):
        old, new = previous["frames"][k], current["frames"][k]
        assert old["trend"]["direction"] == side and new["trend"]["direction"] == -side
        assert old["data_version"] != new["data_version"]
        assert old["latest_confirmed_candle_time"] + STEPS[k] == new["latest_confirmed_candle_time"]
    monkeypatch.setattr(service, "now", lambda: clock)
    monkeypatch.setattr(api, "now", lambda: clock)
    s.c.item = lambda k: quote(clock) if k == "price" else dict(state="stale")
    s.contract = specification(clock)
    s.configure(Profile(**(PARAM | dict(enabled=[NAMES[0]]))))
    s.engine.run = lambda *args, **kw: previous if clock < AT else current
    s.tick()
    snapshot = json.loads(api.current(s).body)["active"][0]["snapshot"]
    assert snapshot["revision"] == [0, 0] and snapshot["side"] == side
    clock = AT
    s.tick()
    response = json.loads(api.current(s).body)
    assert response["ready"] and not response["active"]
    assert list(s.key[0][2:]) == snapshot["revision"]
    detail = json.loads(api.detail(snapshot["id"], s).body)
    assert detail["record"]["snapshot"] == snapshot
    assert [e["state"] for e in detail["events"]] == ["已失效", "等待入场"]
    assert "取消待入场计划" in detail["record"]["note"]
    assert "主要趋势" in detail["record"]["note"]


@pytest.mark.parametrize("j", range(6))
@pytest.mark.parametrize("d", [-1, 1])
def test_continuity_without_new_signal(runner, j, d):
    from app.strategy.continuity import REASONS, invalidation
    from app.strategy.validation import publication

    s = runner
    a = sample(j, d)
    t = ticket(j, d)
    publication(t, detect(a), a, P, DEFAULT, AT, QUOTE, RULE)
    assert t["basis"]["version"] == DEFAULT.lifecycle[j]
    f = a["frames"]
    f["5m"]["indicators"]["rvol"] = 0.5
    assert not any(x["confirmed"] for x in detect(a))
    assert not invalidation(t, f, DEFAULT)
    assert invalidation(dict(t, basis=dict(version="old")), f, DEFAULT)
    s.analysis = a
    m = f["15m"]
    with s.db.begin() as conn:
        sql = conn.exec_driver_sql
        assert not publish(sql, t, [], P, AT)
        original = records(sql, AT)[0]["snapshot"]
        s.monitor(sql, AT + 1000, True, QUOTE, [], None)
        assert records(sql, AT + 1000, active=True)[0]["state"] == "已进入区间"
        if j in (0, 1):
            for k in ("4h", "1h", "1d", "1w"):
                f[k]["trend"]["direction"] = -d
        elif j == 2:
            m["indicators"]["close"] = t["basis"]["level"]
        elif j == 3:
            m["volatility"]["phase"] = "扩张"
            assert invalidation(t, f, DEFAULT)
            m["volatility"]["phase"] = "平稳"
            m["indicators"]["close"] = t["basis"]["high"] + 1
        elif j == 4:
            m["divergences"][0]["status"] = "已失效"
        else:
            f["30m"]["trend"]["direction"] = 0
        assert invalidation(t, f, DEFAULT) == REASONS[j]
        s.monitor(sql, AT + 2000, True, QUOTE, [], None)
        assert not records(sql, AT + 2000, active=True)
        row = records(sql, AT + 2000)[0]
        assert row["state"] == "已失效" and REASONS[j] in row["note"]
        assert row["snapshot"] == original


@pytest.mark.parametrize("d", [1, -1])
def test_volume_and_observed_entry_preserved(runner, d):
    from check_phase4_guards import BEFORE, quote, window

    s = runner
    old = window(BEFORE - 10000, d)
    q = quote(BEFORE - 10000)
    t = build(old, detect(old)[0], q, specification(q["time"]), q["time"], P, DEFAULT, {})
    current = window(AT, d)
    f = current["frames"]
    with s.db.begin() as conn:
        sql = conn.exec_driver_sql
        assert not publish(sql, t, [], P, q["time"])
        original = records(sql, AT)[0]["snapshot"]
        s.analysis = old
        s.monitor(sql, q["time"] + 1000, True, q, [], None)
        s.analysis = current
        f["5m"]["indicators"]["rvol"] = DEFAULT.rvol - 0.01
        s.monitor(sql, AT, True, QUOTE, [], None)
        assert records(sql, AT)[0]["state"] == "已进入区间"
        f["5m"]["indicators"]["rvol"] = DEFAULT.rvol
        s.monitor(sql, AT + 1000, True, QUOTE, [], None)
        assert records(sql, AT + 1000)[0]["state"] == "入场条件满足"
        s.analysis = window(AT, -d)
        s.monitor(sql, AT + 2000, True, QUOTE, [], None)
        row = records(sql, AT + 2000)[0]
        assert "未推断成交或平仓" in row["note"]
        assert row["snapshot"] == original and not records(sql, AT + 2000, active=True)
        sequence = sql("SELECT state FROM strategy_event ORDER BY seq").scalars().all()
        assert sequence == ["等待入场", "已进入区间", "入场条件满足", "已失效"]


@pytest.mark.parametrize(
    "field",
    (
        "id name side mode basis anchor min_volume condition algorithm config risk_version "
        "analysis analysis_config input_hash inputs versions score warnings grade cancel signal "
        "created next_check expires available market_time reason evidence funding validation "
        "zone room stop_basis confirmation main"
    ).split(),
)
def test_single_field_rejection(field):
    from app.strategy.validation import PublicationError, publication

    a = sample()
    t = ticket()
    signals = detect(a)
    publication(t, signals, a, P, DEFAULT, AT, QUOTE, RULE)
    mutations = dict(
        id="f" * 64,
        name=NAMES[1],
        side=-1,
        mode="限价区间",
        anchor=t["anchor"] + 1,
        min_volume=0,
        inputs=dict(t["inputs"], **{"4h": "changed"}),
        versions=dict(t["versions"], **{"1h": "changed"}),
        score=dict(t["score"], total=100),
        warnings=t["warnings"][1:],
        signal=t["signal"] - 1,
        basis=dict(version="trend-0"),
    )
    t[field] = mutations.get(field, "altered")
    with pytest.raises(PublicationError) as error:
        publication(t, signals, a, P, DEFAULT, AT, QUOTE, RULE)
    assert error.value.detail["field"] == field
    assert error.value.detail["blocking"] and error.value.detail["stage"] == "publication"


def test_independent_nested_evidence_and_candidate():
    from app.strategy.validation import PublicationError, publication

    a = sample()
    signals = detect(a)
    t = ticket()
    for path, value in (
        (("score", "parts", 0, "points"), 0),
        (("score", "parts", 3, "reason"), "changed"),
        (("score", "parts", 1, "weight"), 0),
        (("score", "parts", 2, "deduction"), 99),
        (("evidence", "5m", "indicators", "rvol"), 0),
        (("evidence", "4h", "available"), AT + 1),
        (("warnings", 0), "changed"),
        (("min_volume",), True),
    ):
        altered = deepcopy(t)
        part = altered
        for name in path[:-1]:
            part = part[name]
        part[path[-1]] = value
        with pytest.raises(PublicationError) as error:
            publication(altered, signals, a, P, DEFAULT, AT, QUOTE, RULE)
        assert error.value.detail["field"] == path[0]
    with pytest.raises(PublicationError, match="unexpected_field"):
        publication(dict(t, published=AT), signals, a, P, DEFAULT, AT, QUOTE, RULE)
    signals[0]["anchor"] = t["anchor"] = 49999
    with pytest.raises(PublicationError, match="candidate_mismatch"):
        publication(t, signals, a, P, DEFAULT, AT, QUOTE, RULE)


def test_publication_block_exposed_without_persistence(runner, monkeypatch):
    def corrupt(*args):
        plan, reasons = choose(*args)
        plan["id"] = "0" * 64
        return plan, reasons

    monkeypatch.setattr(service, "choose", corrupt)
    runner.tick()
    body = json.loads(api.current(runner).body)
    assert not body["active"] and runner.stats["rejected"] == 1
    assert body["blocks"][0] == dict(
        stage="publication", code="field_mismatch", field="id", blocking=True
    )
    with runner.db.connect() as conn:
        assert not records(conn.exec_driver_sql, AT)


def test_thesis_breaks_and_observation_limits(runner):
    from app.strategy.continuity import invalidation

    t = ticket(2)
    f = sample(2)["frames"]
    structure = f["15m"]["market_structure"]
    structure["failed"].append(structure["breaks"][-1])
    assert invalidation(t, f, DEFAULT)
    t = ticket(4)
    f = sample(4)["frames"]
    f["15m"]["indicators"]["close"] = t["basis"]["level"]
    assert invalidation(t, f, DEFAULT)
    s = runner
    s.tick()
    s.analysis["frames"]["15m"]["volatility"]["rank"] = 0.9
    s.profile = Profile(**(PARAM | dict(max_rank="85")))
    with s.db.begin() as conn:
        sql = conn.exec_driver_sql
        s.monitor(sql, AT, True, QUOTE, [], None)
        assert "波动上限" in records(sql, AT)[0]["note"]
