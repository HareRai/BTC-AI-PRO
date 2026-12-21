"""Synthetic PR #8 boundary cases using the minute replay and the private report API."""

import csv
import io
from decimal import Decimal as D

import pytest
from test_backtest import START, bar
from test_backtest_data import fixture as fixture
from test_backtest_execution import mirror, pending
from test_backtest_jobs import BASE
from test_backtest_jobs import lab as lab

from app.backtest.data import MINUTE
from app.backtest.jobs import enqueue, store
from app.backtest.report import assemble


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("model", ["limit", "trigger"])
def test_open_outside_deviation_precedes_later_eligible_price(side, model):
    replay, order = pending(side, model)
    # Opening breach is observable before both a reversal and a possible stop.
    opening = 50251 if model == "limit" else 49749
    replay.minute(START, mirror(side, opening, 50300, 49400, 50000), {})
    (event,) = replay.book.events
    assert (event["at"], event["kind"], event["reason"]) == (START, "cancel", "开盘越界")
    assert order["state"] == "已失效" and not replay.orders
    assert replay.book.fills == replay.book.ambiguities == 0
    replay.minute(START + MINUTE, bar(), {})
    assert not replay.book.positions and not replay.book.trades


@pytest.mark.parametrize("side", [1, -1])
def test_limit_touch_then_penetration_at_deviation_boundary(side):
    replay, order = pending(side, "limit")
    # A touch is insufficient. A one-tick penetration is sufficient, and
    # reaching the exact deviation threshold does not exceed it.
    replay.minute(START, mirror(side, 50050, 50250, 50050, 50050), {})
    assert replay.orders == [order] and not replay.book.fills
    replay.minute(START + MINUTE, mirror(side, 50050, 50250, D("50049.9"), 50050), {})
    fill = next(e for e in replay.book.events if e["kind"] == "fill")
    assert fill["maker"] and fill["price"] == order["ticket"]["plan"]["entry"]
    assert fill["entry_phase"] == "intrabar" and not replay.book.ambiguities
    assert fill["at"] == START + 2 * MINUTE


@pytest.mark.parametrize("side", [1, -1])
def test_deferred_stop_survives_multiple_empty_minutes_and_worse_reopen(side):
    replay, _ = pending(side, "market")
    replay.minute(START, bar(), {})
    book = replay.book
    (position,) = book.positions
    settlement = START + 2 * MINUTE
    rate = D("0.0001")
    replay.minute(START + MINUTE, mirror(side, 49400, 49400, 49400, 49400, 0), {settlement: rate})
    replay.minute(settlement, bar(50000, 50000, 50000, 50000, 0), {})
    assert book.fills == 1 and book.deferred == 2 and not book.trades
    assert position["funding"] == (50000 - side * 600) * position["qty"] * side * rate
    replay.minute(settlement + MINUTE, mirror(side, 49000, 52000, 48900, 50000), {})
    (trade,) = book.trades
    assert trade["reason"] == "deferred_stop" and trade["leg"] == 0
    assert trade["exit"] == 50000 - side * 1000
    assert trade["deferred_exits"] == 2 and book.fills == 2
    assert trade["net"] < 0 and trade["closed"] == START + 4 * MINUTE
    book.reconcile()


def test_zero_volume_incident_persists_without_a_trade(lab):
    client, study, snapshot = lab
    replay, order = pending(-1, "market", study.start, study)
    replay.count.update(signals=1, valid=1)
    replay.minute(study.start, bar(50000, 50000, 50000, 50000, 0), {})
    for t in range(study.start + MINUTE, study.end, MINUTE):
        replay.minute(t, snapshot.rows["1m"][t], snapshot.rates)
    report, rows = assemble(snapshot, study, [replay], snapshot.check(study.start, study.end))
    key = enqueue(study)
    store(key, report, rows)
    url = BASE + "/" + key
    exported = client.get(url + "/export").json()
    metrics = exported["metrics"]
    assert metrics["liquidity_rejections"] == 1
    assert metrics["trades"] == metrics["fills"] == metrics["filled"] == 0
    assert metrics["win_rate"] is None and D(metrics["net"]) == 0
    (incident,) = exported["incidents"]
    assert incident == client.get(url + "/events").json()["data"][0]
    assert incident["reason"] == "no_liquidity" and incident["key"] == order["ticket"]["id"]
    assert incident["minute"] == study.start and incident["at"] == study.start + MINUTE
    assert D(incident["estimated_qty"]) > 0 and D(incident["volume"]) == 0

    def csv_export(fmt):
        response = client.get(url + "/export?format=" + fmt)
        assert response.status_code == 200 and response.headers["content-type"].startswith(
            "text/csv"
        )
        return list(csv.DictReader(io.StringIO(response.text)))

    assert csv_export("csv") == []
    (row,) = csv_export("incidents")
    for field in ("key", "seq", "reason", "side", "volume", "estimated_qty", "minute", "at"):
        assert row[field] == str(incident[field])
