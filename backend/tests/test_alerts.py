import pytest
from test_strategy import AT, sample
from test_strategy import runner as runner

from app.monitor.alerts import Rule, assess, change, market_items, prices
from app.monitor.store import transaction


@pytest.mark.parametrize(
    "mode,values",
    [
        ("up", [99, 100, 101, 99, 103]),
        ("down", [101, 100, 99, 101, 97]),
        ("above", [101, 102, 100, 99, 101]),
        ("below", [99, 98, 100, 101, 99]),
    ],
)
def test_crossing(runner, mode, values):
    with transaction(runner.db) as sql:
        rule = Rule(name="示例", mode=mode, target="100", repeat=True, cooldown=0)
        change(sql, "a", rule, AT)
        change(sql, "a", rule, AT)
        for i, value in enumerate(values):
            t = AT + i * 2000
            for _ in range(2):
                prices(sql, t, {"price": (t, value)})
        assert sql("select count(*) from price_hit").scalar() == 2
        change(sql, "a", rule, AT, 1)
        with pytest.raises(ValueError):
            change(sql, "a", rule, AT, 1)
        with pytest.raises(ValueError):
            change(sql, "a", rule.model_copy(update={"repeat": False}), AT)
        with pytest.raises(ValueError):
            change(sql, "b", rule.model_copy(update={"expires": AT}), AT)
        with pytest.raises(ValueError):
            Rule(name="x", mode="rise", target="101")


@pytest.mark.parametrize("mode,d", [("rise", 1), ("fall", -1)])
def test_window(runner, mode, d):
    with transaction(runner.db) as sql:
        change(sql, "a", Rule(name="示例", mode=mode, target="2", window=60), AT)
        for i in range(8):
            t = AT + 10000 * i
            prices(sql, t, {"price": (t, 100 if i < 6 else 100 + d * 2)})
        assert sql("select count(*) from price_hit").scalar() == 1
        assert sql("select enabled from price_rule").scalar() == 0
        assert sql("select count(*) from delivery").scalar() == 1
        prices(sql, t, {"price": (t + 1, 100)})
        prices(sql, t + 60000, {"price": (t + 60000, 100)})
        assert sql("select count(*) from price_point").scalar() == 1


def test_risk(runner):
    c = runner.c
    runner.analysis = sample()
    runner.analysis["frames"]["1m"]["indicators"]["rvol"] = 4
    runner.analysis["frames"]["1m"]["volatility"]["rank"] = 0.99
    runner.analysis["critical_conflict"] = True
    health = dict(
        state="limited",
        valid=True,
        connection="connected",
        errors={"1m": "timeout"},
        stats={"limits": 1},
    )
    values = dict(
        price=dict(price=100),
        premiumIndex=dict(markPrice=101, indexPrice=100, lastFundingRate="0.002"),
        depth=dict(bids=[[1, 100]], asks=[[2, 1]]),
        openInterest=dict(unit="BTC", openInterest=100),
    )
    c.item = lambda k: dict(state="live", time=t, data=values.get(k), unit_confirmed=True)
    with transaction(runner.db) as sql:
        for i in range(7):
            t = AT + 10000 * i
            if i:
                values["openInterest"]["openInterest"] *= 2
            if i == 6:
                values["price"]["price"] = 102
            assess(sql, t, c, runner, health, {}, market_items(c))
        names = sql("select code from monitor_risk").scalars().all()
        assert len(names) == len(set(names))
        assert {
            "资金费率异常",
            "盘口失衡",
            "持仓量异常变化",
            "一分钟急涨",
            "波动率升高",
            "成交量异常",
            "多周期趋势冲突",
            "API 请求受限",
            "历史补偿异常",
        } <= set(names)
        health.update(state="live", errors={})
        assess(sql, t, c, runner, health, {}, market_items(c))
        assert sql("select recovered from monitor_risk where code='API 请求受限'").scalar() == t


def test_missing_sample_cannot_prove_recross_or_reset_level(runner):
    with transaction(runner.db) as sql:
        for mode in ("up", "above"):
            change(sql, mode, Rule(name=mode, mode=mode, target="100", repeat=True, cooldown=0), AT)
        for elapsed, value in [(0, 101), (16000, 101), (17000, 99), (31000, 101)]:
            prices(sql, AT + elapsed, {"price": (AT + elapsed, value)})
        assert sql("SELECT count(*) FROM price_hit WHERE rule='up'").scalar() == 0
        assert sql("SELECT count(*) FROM price_hit WHERE rule='above'").scalar() == 2
