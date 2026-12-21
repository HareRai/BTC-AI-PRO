"""PR #8. Synthetic bars only. Run the real ledger, minute engine and exports."""

import csv
import io
import json
from copy import deepcopy
from decimal import Decimal as D

import pytest
from test_backtest import START, bar, cfg, history, order
from test_backtest_data import fixture as fixture
from test_backtest_jobs import BASE
from test_backtest_jobs import lab as lab

from app.backtest.data import MINUTE
from app.backtest.jobs import enqueue, store
from app.backtest.ledger import Ledger, entry_price
from app.backtest.replay import Replay
from app.backtest.report import assemble
from app.strategy.signals import detect


def pending(d, kind, start=START, study=None):
    r = Replay(study or cfg())
    o = dict(order(d), kind=kind, ready=start)
    o["ticket"].update(signal=start - MINUTE, created=start - MINUTE, expires=start + 10 * MINUTE)
    r.last_volume = D(100)
    r.history.append(o)
    r.orders.append(o)
    return r, o


def mirror(d, opening=50060, high=50300, low=50049, close=50050, volume=100):
    if d == 1:
        return bar(opening, high, low, close, volume)
    return bar(100000 - opening, 100000 - low, 100000 - high, 100000 - close, volume)


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("kind", ["market", "limit", "trigger"])
def test_zero_volume_blocks_every_order_then_recovers(d, kind):
    r, o = pending(d, kind)
    candle = (
        bar(50000, 50000, 50000, 50000, 0)
        if kind == "market"
        else mirror(d, 50000, 50100, 49900, 50000, 0)
    )
    assert entry_price(o, candle) is None
    direct = Ledger(r.cfg)
    assert not direct.enter(START, deepcopy(o), candle)
    r.minute(START, candle, {})
    b = r.book
    assert not b.positions and not b.trades and b.fills == 0 and b.balance == b.initial
    reject = b.events[0]
    assert reject["kind"] == "unfilled" and reject["reason"] == "no_liquidity"
    assert reject["at"] == START + MINUTE and reject["estimated_qty"] > 0
    if kind == "market":
        assert not r.orders and o["state"] == "已失效"
        r, o = pending(d, kind)
        r.last_volume = D(0)
    good = bar(50000, 50100, 49900, 50000, 100)
    r.minute(START + MINUTE, good, {})
    assert not r.book.positions  # Prior minute still has no participation budget.
    if kind == "market":
        r, o = pending(d, kind, START + 2 * MINUTE)
    r.minute(START + 2 * MINUTE, good, {})
    assert r.book.fills == 1 and o["state"] == "模拟成交"
    assert r.book.positions[0]["entered"] == START + 3 * MINUTE


@pytest.mark.parametrize("d", [1, -1])
def test_signal_and_ex_ante_allocation_do_not_read_completed_bar(d):
    evidence = history(0, d)
    tickets = []
    estimates = []
    for v in (0, D("0.0001"), 1, 999):
        r = Replay(cfg())
        r.decide(evidence, D(50000), detect(evidence), None)
        o = r.orders[0]
        original = deepcopy(o["ticket"])
        o.update(ready=START + MINUTE, kind="market", volume=D(100))
        r.last_volume = D(100)
        estimates.append(r.book.estimate(o, D(50000)))
        r.minute(START + MINUTE, bar(v=v), {})
        assert original == o["ticket"]
        tickets.append(original)
        assert o["estimated_qty"] == estimates[-1]["qty"]
        assert bool(r.book.positions) == (v >= 1)
        if v >= 1:
            assert r.book.positions[0]["qty"] == o["estimated_qty"]
        else:
            assert o["last_rejection"] == "no_liquidity"
    assert all(t == tickets[0] for t in tickets)
    assert all(x == estimates[0] for x in estimates)


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("kind", ["limit", "trigger"])
def test_cancel_vs_entry_mirrored_paths_and_open_priority(d, kind):
    # Same extremes permit open-high-low-close and open-low-high-close.
    r, o = pending(d, kind)
    c = mirror(d) if kind == "limit" else mirror(d, 50000, 50060, 49700, 50050)
    r.minute(START, c, {})
    assert not r.orders and not r.book.positions and not r.book.fills
    assert [e["kind"] for e in r.book.events] == ["ambiguous", "cancel"]
    event = r.book.events[0]
    assert event["decision"] == "cancel_first" and event["entry_phase"] == "intrabar"
    assert event["entry"] and event["cancel"] and event["side"] == d
    assert event["key"] == o["ticket"]["id"] and event["at"] == START + MINUTE
    assert o["ambiguity"]["decision"] == "cancel_first"
    assert not r.book.enter(START + MINUTE, o, bar())
    immediate = mirror(d, 50040, 50300, 50039, 50050) if kind == "limit" else mirror(d)
    r, o = pending(d, kind)
    r.minute(START, immediate, {})
    assert o["entry_phase"] == "open" and r.book.fills == 1
    assert r.book.events[0]["at"] == START + MINUTE and not r.book.ambiguities
    assert not r.book.events[0]["maker"]


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("kind", ["limit", "trigger"])
def test_competing_stop_is_not_erased_by_cancel(d, kind):
    r, o = pending(d, kind)
    candle = mirror(d, 50060 if kind == "limit" else 50000, 52000, 49400, 50050)
    r.minute(START, candle, {})
    b = r.book
    x = b.trades[0]
    assert not b.positions and x["net"] < 0 and x["reason"] == "stop"
    assert x["entry_phase"] == "intrabar" and x["ambiguous"]
    assert x["ambiguities"] == [o["ambiguity"]]
    assert o["ambiguity"]["decision"] == "entry_then_stop"
    assert b.ambiguities == 1 and b.fills == 2 and x["leg"] == 0
    assert x["closed"] == x["entered"] == START + MINUTE
    assert all(e["at"] == START + MINUTE for e in b.events)
    b.reconcile()


@pytest.mark.parametrize("d", [1, -1])
def test_open_priority_no_favorable_targets_partial_exit_and_gap(d):
    r, o = pending(d, "market")
    r.last_volume = D(".25")
    r.minute(START, mirror(d, 50000, 52000, 49999, 50010), {})
    b = r.book
    x = b.positions[0]
    assert x["qty"] == D(".0025") and x["leg"] == 0
    assert x["ambiguities"][0]["decision"] == "ignore_entry_targets"
    assert b.events[1]["partial"]
    r.minute(
        START + MINUTE, mirror(d, 50000, 51000, 49999, 50990), {START + 2 * MINUTE: D(".0001")}
    )
    assert x["leg"] == 1
    assert x["funding"] == D(50000 + 990 * d) * x["left"] * d * D(".0001")
    r.minute(START + 2 * MINUTE, mirror(d, 49000, 49050, 48950, 49000), {})
    assert x["reason"] == "gap_stop" and x["exit"] == 50000 - 1000 * d
    fills = [e for e in b.events if e["kind"] == "fill"]
    assert len(fills) == 3
    fees = sum(e["price"] * e["qty"] * D("0.0005") for e in fills)
    realized = sum((e["price"] - fills[0]["price"]) * e["qty"] * d for e in fills[1:])
    assert x["fees"] == fees and x["slippage"] > 0
    assert b.balance == b.initial + realized - fees - x["funding"]
    b.reconcile()


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("stop", [True, False])
def test_zero_volume_never_exits_or_forgets_stop(d, stop):
    r, o = pending(d, "market")
    r.minute(START, bar(), {})
    b = r.book
    x = b.positions[0]
    v = 49000 if stop else 52000
    if not stop:
        x["invalid"] = "趋势反转"
    r.minute(START + MINUTE, mirror(d, v, v, v, v, 0), {})
    assert b.fills == 1 and b.positions and b.deferred == 1
    assert any(e["kind"] == "illiquid_position" for e in b.events)
    r.minute(START + 2 * MINUTE, bar(), {})
    assert x["reason"] == ("deferred_stop" if stop else "risk_exit")
    assert x["exit"] == (x["stop"] if stop else D(50000))
    assert x["deferred_exits"] == 1 and x["leg"] == 0
    b.reconcile()


def test_cannot_settle_at_zero_volume_end():
    r, _ = pending(1, "market", study=cfg(end=START + 2 * MINUTE))
    r.minute(START, bar(), {})
    with pytest.raises(ValueError, match="期末无成交量"):
        r.minute(START + MINUTE, bar(v=0), {})
    assert not r.book.trades and r.book.positions


@pytest.mark.parametrize("stopped", [True, False])
def test_actual_execution_report_and_persisted_history_agree(lab, stopped):
    client, study, s = lab
    start = study.start
    r, o = pending(1, "limit", start, study)
    r.count.update(signals=1, valid=1)
    r.minute(start, mirror(1, low=49400 if stopped else 50049), {})
    for at in range(start + MINUTE, study.end, MINUTE):
        r.minute(at, s.rows["1m"][at], s.rates)
    report, rows = assemble(s, study, [r], s.check(start, study.end))
    key = enqueue(study)
    store(key, report, rows)
    url = BASE + "/" + key

    def section(name):
        return client.get(url + "/" + name).json()["data"]

    record = section("report")
    assert record["metrics"]["ambiguity_events"] == 1
    assert record["metrics"]["cancelled_ambiguous"] == int(not stopped)
    assert record["metrics"]["ambiguous"] == int(stopped)
    incident = record["incidents"][0]
    assert incident == section("events")[0]
    assert incident["decision"] == section("orders")[0]["ambiguity"]["decision"]
    assert [incident] == client.get(url + "/export").json()["incidents"]
    assert incident["decision"] in client.get(url + "/export?format=md").text

    def exported(fmt):
        return list(csv.DictReader(io.StringIO(client.get(url + "/export?format=" + fmt).text)))

    assert exported("incidents")[0]["decision"] == incident["decision"]
    trades = exported("csv")
    assert len(trades) == len(section("trades")) == int(stopped)
    if stopped:
        assert json.loads(trades[0]["ambiguities"]) == section("trades")[0]["ambiguities"]
        assert trades[0]["entry_phase"] == "intrabar"
