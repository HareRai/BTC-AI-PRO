"""Explicit artificial orders and candles for adversarial offline checks."""

from decimal import Decimal as D

import pytest
from test_strategy import AT, DEFAULT, NAMES, P, detect, sample, ticket

from app.backtest.clock import MODE, select
from app.backtest.config import Study
from app.backtest.ledger import Ledger, entry_price, execution
from app.backtest.metrics import drawdown, performance, trade_stats
from app.backtest.replay import Replay
from app.strategy.signals import admit

START = AT - 4000


def cfg(**kw):
    return Study(**(dict(profile=P, start=START, end=START + 86400000) | kw))


def order(d=1, j=0):
    return dict(
        ticket=ticket(j, d),
        atr=D(500),
        kind="market",
        volume=D(100),
        regime="测试",
        updated=AT,
        state="等待入场",
    )


def bar(o=50000, h=50020, low=49980, c=50000, v=100):
    return tuple(map(D, (o, h, low, c, v)))


@pytest.mark.parametrize("d", [-1, 1])
@pytest.mark.parametrize("gain", [-100, 100])
def test_cash_flow(d, gain):
    b = Ledger(cfg())
    assert b.enter(START, order(d), bar())
    x = b.positions[0]
    q = x["qty"]
    entry = D(50000 + 10 * d)
    assert x["entry"] == entry and x["initial_risk"] <= P.budget
    account = b.account(D(50000))
    assert account["margin"] == q * 25000 and account["unrealized"] == -10 * q
    assert account["free"] == account["equity"] - account["margin"]
    b.settle(START + 10, D(50000), D(".0001"))
    b.settle(START + 20, D(50000), D("-.0002"))
    assert x["funding"] == -d * q * 5
    close = D(50000 + d * gain)
    b.leave(START + 30, x, close, "manual_test")
    exit_price = D(
        {(1, 100): "50089.9", (1, -100): "49890", (-1, 100): "49910", (-1, -100): "50110.1"}[
            d, gain
        ]
    )
    assert x["exit_average"] == exit_price
    expected = q * (d * (exit_price - entry) - (entry + exit_price) * D(".0005") + 5 * d)
    assert x["net"] == expected and x["gross"] == q * gain
    assert b.balance == P.capital + expected and x["r"] == expected / x["initial_risk"]
    b.reconcile()
    b.events[0]["balance"] += 1
    with pytest.raises(ArithmeticError):
        b.reconcile()


@pytest.mark.parametrize("side", [-1, 1])
def test_ambiguous_and_gaps(side):
    for stress, why in (("", "stop"), ("targets_first", "tp3")):
        b = Ledger(cfg(), stress)
        assert b.enter(START, order(side), bar())
        x = b.positions[0]
        b.manage(START + 60000, x, bar(h=55000, low=45000))
        assert x["ambiguous"] and x["reason"] == why and b.fills == (2 if not stress else 4)
        b.reconcile()
    for gap in (False, True):
        b = Ledger(cfg())
        assert b.enter(START, order(side), bar())
        x = b.positions[0]
        o = 50000 - 2000 * side if gap else 50000
        b.manage(START + 60000, x, bar(o, 53000, 47000), True)
        assert x["reason"] == ("gap_stop" if gap else "stop")
        assert x["exit"] == (o if gap else x["stop"])


def test_partials_limits_and_costs():
    t = order()
    t.update(kind="limit", volume=D("0.25"))
    assert entry_price(t, bar(50100, 50200, 50050)) is None
    assert entry_price(t, bar(50100, 50200, 50049)) == 50050
    assert not entry_price(t, bar(v=0))
    b = Ledger(cfg())
    assert b.enter(START, t, bar(50100, 50200, 50049))
    x = b.positions[0]
    assert x["qty"] == D("0.0025") and x["fees"] == D("50050") * x["qty"] * D(".0002")
    b.manage(START + 60000, x, bar(h=51000))
    assert x["leg"] == 1 and x["left"] == x["qty"] - x["parts"][0]
    b.leave(START + 120000, x, D(50000), "risk_exit")
    b.reconcile()
    t["kind"] = "trigger"
    assert not entry_price(t, bar())
    assert entry_price(t, bar(h=50100)) == 50050
    for model, want in [
        ("bps", "50005"),
        ("fixed", "50001"),
        ("volatility", "50005"),
        ("percent", "50500"),
    ]:
        assert execution(cfg(slip_model=model, slip_size=1), D(50000), 1, D(500)) == D(want)
    b.balance = D(1)
    assert not b.enter(AT, t, bar(h=50100))
    assert b.limit(AT, D(50000)) and b.halted
    b.balance = D(0)
    assert b.limit(AT, D(50000))


def history(j=0, d=1):
    a = sample(j, d)
    for item in [a, *a["frames"].values()]:
        item.update(mode=MODE, freshness="历史")
    return a


@pytest.mark.parametrize("j", range(6))
@pytest.mark.parametrize("d", [-1, 1])
def test_history_gate(j, d):
    a = history(j, d)
    assert admit(a, AT)
    signals = [x for x in detect(a) if x["name"] == NAMES[j]]
    t, _ = select(a, signals, P, DEFAULT, D(50000))
    assert t["plan"] == ticket(j, d)["plan"] and t["risk"] == ticket(j, d)["risk"]
    r = Replay(cfg())
    r.decide(a, D(50000), signals, None)
    assert len(r.orders) == 1 and not r.book.positions
    r.decide(a, D(50000), signals, None)
    assert r.orders[0]["state"] == "已进入区间" and len(r.orders) == 1
    r.orders[0]["updated"] = START - 300001
    r.decide(a, D(50000), signals, None)
    assert r.orders[0]["ready"] == AT
    r.minute(t["expires"], bar(), {})
    assert not r.orders and r.count["expired"] == 1 and not r.book.positions
    a["frames"]["4h"]["available_at"] += 1
    assert select(a, signals, P, DEFAULT, D(50000))[0] is None


def test_metrics_boundaries():
    r = Replay(cfg())
    r.minute(START, bar(), {})
    r.minute(r.cfg.end - 60000, bar(), {})
    m, _, _ = performance(r)
    assert m["net"] == 0 and m["sharpe"] is m["win_rate"] is m["profit_factor"] is None
    points = [dict(at=j, equity=D(n)) for j, n in enumerate([100, 120, 60, 70, 120, 100])]
    assert drawdown(points) == dict(
        max_drawdown=0.5, drawdown_amount=60, duration_ms=3, recovery_ms=2
    )
    for d in (-1, 1):
        trades = [dict(net=d, entered=0, closed=1, r=d, cost=0)] * 3
        stats = trade_stats(trades)
        assert stats["win_rate"] == int(d > 0) and stats["avg_r"] == d
        assert stats["max_losses"] + stats["max_wins"] == 3
        assert stats["profit_factor"] == (0 if d < 0 else None)
