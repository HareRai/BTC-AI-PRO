"""Deterministic synthetic ledgers, never real BingX data or realized trading returns."""

import re
from decimal import Decimal
from fractions import Fraction

import pytest
from check_phase7 import metric_event
from test_ai_reports import get, post, until
from test_ai_reports import owner as owner
from test_backtest import cfg
from test_strategy import AT
from test_strategy import runner as runner

from app.ai import api
from app.ai.backtest_metric_contract import canonical
from app.ai.provider import MockAIProvider
from app.backtest import jobs
from app.backtest.metrics import performance
from app.backtest.validation import design, summarize
from app.monitor.store import transaction

D = Decimal
ECONOMICS = (
    "trades",
    "wins",
    "losses",
    "return_rate",
    "drawdown",
    "win_rate",
    "net",
    "payoff",
    "profit_factor",
    "avg_r",
    "fees",
    "slippage",
    "funding",
    "missing_funding",
)


def ledger(replay, entries, funded_missing):
    account = replay.book
    start = replay.cfg.start
    cash = account.initial
    replay.curve = [dict(at=start, equity=cash)]
    replay.missing_funding = funded_missing
    for i, (gross, fee, slip, fund, risk) in enumerate(entries):
        gross, fee, slip, fund, risk = map(D, (gross, fee, slip, fund, risk))
        net = gross - fee - slip - fund
        at = start + (i + 1) * 60_000
        account.trades.append(
            dict(
                net=net,
                gross=gross,
                fees=fee,
                slippage=slip,
                funding=fund,
                cost=fee + slip + fund,
                r=net / risk,
                entered=at - 1,
                closed=at,
                ambiguous=False,
            )
        )
        cash += net
        replay.curve.append(dict(at=at, equity=cash))
    replay.curve.append(dict(at=replay.cfg.end, equity=cash))
    account.balance = cash


def reference(entries, capital, funding_missing):
    """Compute using fractions and cumulative sums without calling product calculations."""
    values = [tuple(Fraction(v) for v in row) for row in entries]
    net = [row[0] - sum(row[1:4]) for row in values]
    wins = [n for n in net if n > 0]
    losses = [-n for n in net if n < 0]
    r = [n / row[4] for n, row in zip(net, values, strict=True)]
    cap = Fraction(capital)
    equity = [cap + sum(net[:i]) for i in range(len(net) + 1)]
    drawdown = max((max(equity[: i + 1]) - v) / max(equity[: i + 1]) for i, v in enumerate(equity))
    return dict(
        trades=len(net),
        wins=len(wins),
        losses=len(losses),
        return_rate=sum(net) / cap,
        drawdown=drawdown,
        win_rate=Fraction(len(wins), len(net)) if net else None,
        net=sum(net),
        payoff=(sum(wins) / len(wins)) / (sum(losses) / len(losses)) if wins and losses else None,
        profit_factor=sum(wins) / sum(losses) if losses else None,
        avg_r=sum(r) / len(net) if net else None,
        fees=sum(row[1] for row in values),
        slippage=sum(row[2] for row in values),
        funding=sum(row[3] for row in values),
        missing_funding=funding_missing,
    )


def decimals(data, wanted):
    for k, v in wanted.items():
        candidate = data[k]
        if v is None:
            assert candidate is None, (k, candidate)
        elif k in ("net", "fees", "slippage", "funding"):
            assert Fraction(candidate) == v, (k, candidate, v)
        else:
            assert float(candidate) == pytest.approx(float(v), rel=1e-14, abs=1e-15), (
                k,
                candidate,
                v,
            )


def details(report, scope):
    backtest = next(s["text"] for s in report["sections"] if s["id"] == "backtest")
    (snippet,) = re.findall(rf"指标明细\[{scope}\]；([^。]+)", backtest)
    spec = {
        "net": ("净收益", "USDT"),
        "payoff": ("平均盈亏比", "倍"),
        "profit_factor": ("Profit Factor", "倍"),
        "avg_r": ("平均R倍数", "R"),
        "fees": ("手续费", "USDT"),
        "slippage": ("滑点", "USDT"),
        "funding": ("资金费", "USDT"),
        "return_rate": ("收益率", "比例"),
        "drawdown": ("最大回撤", "比例"),
        "win_rate": ("胜率", "比例"),
    }
    facts = {}
    for cell in snippet.split("；"):
        k, lhs = cell.split(" ", 1)
        label, value = lhs.split("=")
        if k in spec:
            name, units = spec[k]
            assert label == f"{name}（{units}）"
        assert k not in facts
        facts[k] = None if value == "不可用" else value
    assert tuple(facts) == ECONOMICS
    return facts


# Rows are gross P&L, fee, slippage, signed funding and initial R risk. Not a trading strategy.
PROFIT = ("12.35", ".21", ".04", "-.08", "3")
LOSS = ("-6.3", ".33", ".03", "0.12", "7")
FLAT = ("0.8", ".4", ".2", ".2", "2")
UP = ("5", "1", ".25", "-.25", "1")
DOWN = ("-1", "1", ".5", "1.5", "2")


@pytest.mark.parametrize(
    "full,train,validation,holdout",
    [
        ([PROFIT, LOSS, UP, FLAT], [PROFIT, UP], [DOWN, LOSS, FLAT], [LOSS, UP, FLAT, PROFIT]),
        ([LOSS, DOWN, DOWN, PROFIT], [LOSS, DOWN], [UP, FLAT], []),
        ([UP, DOWN, FLAT], [UP, DOWN], [FLAT], [LOSS, LOSS, PROFIT]),
        ([], [], [], []),
    ],
    ids=["gain", "loss", "zero-net", "zero-trades"],
)
def test_saved_economics_are_displayed_without_recomputing_costs(
    tmp_path, monkeypatch, owner, full, train, validation, holdout
):
    client, app, _ = owner
    c = cfg(start=AT - 4000 - 90 * 86_400_000, end=AT - 4000, research=True)
    books = design(c)
    inputs = {"portfolio": full, "train": train, "validation": validation, "holdout": holdout}
    for item in books:
        ledger(item, inputs.get(item.label, ()), int(item.label == "holdout" and bool(holdout)))
    stats, _, _ = performance(books[0])
    phases = summarize(books)
    archive = tmp_path / "synthetic-economics"
    archive.touch()
    monkeypatch.setenv("BTC_HISTORY", str(archive))
    monkeypatch.setenv("BTC_HISTORY_SHA256", "a" * 64)
    monkeypatch.setenv("BTC_GIT_SHA", "b" * 40)
    key = jobs.enqueue(c)
    jobs.store(
        key,
        dict(config=c.model_dump(mode="json"), metrics=stats, validation=phases),
        {"trades": books[0].book.trades},
    )
    storage = app.state.strategies.db
    storage.engine.dispose()
    api.create_state(app, storage)
    raw = jobs.fetch(key)["report"]
    result = client.get(f"/api/v1/backtests/{key}/validation")
    assert result.status_code == 200
    assert result.json()["data"] == raw["validation"]
    local = get(client, "local?backtest_id=" + key)["report"]
    app.state.ai_provider = MockAIProvider()
    job = post(client, "reports", {"snapshot_id": local["snapshot_id"]})["job"]
    mock = get(client, "reports/" + until(client, job)["report_id"])["report"]
    assert mock["provider"] == "mock"
    assert next(s for s in local["sections"] if s["id"] == "backtest") == next(
        s for s in mock["sections"] if s["id"] == "backtest"
    )
    assert metric_event(key, local, mock)["metrics_contract"] == "closed-backtest-metrics-v3"
    with transaction(storage, False) as sql:
        snap = api.saved_snapshot(sql, local["snapshot_id"])
    for scope in ("full", "train", "validation", "holdout"):
        source = "portfolio" if scope == "full" else scope
        want = reference(
            inputs[source], c.profile.capital, int(scope == "holdout" and bool(holdout))
        )
        stored = raw["validation"]["table"][source]
        decimals(stored, want)
        if scope == "full":
            decimals(
                raw["metrics"]
                | {
                    "return_rate": raw["metrics"]["total_return"],
                    "drawdown": raw["metrics"]["max_drawdown"],
                },
                want,
            )
        local_facts = details(local, scope)
        mock_facts = details(mock, scope)
        assert local_facts == mock_facts == snap["backtest"]["numeric_metrics"][scope]
        decimals(local_facts, want)
        print(scope, local_facts)


@pytest.mark.parametrize(
    "value,want",
    [
        (True, None),
        ("NaN", None),
        ("Infinity", None),
        ("0.00", "0"),
        ("-0.0010", "-0.001"),
        ("123456789012345678901234567890.02", "123456789012345678901234567890.02"),
        ("1e901", None),
        ("55 ", None),
        ("3.2", "3.2"),
    ],
)
def test_numeric_contract_preserves_money_precision_and_rejects_nonfinite(value, want):
    assert canonical({"net": value}, "net") == want


def test_unavailable_not_substituted_and_old_holdout_scope():
    from app.ai.backtest_evidence import explanation, partitions
    from app.ai.backtest_metric_contract import capture

    historical = {
        "table": {"holdout": {"start": 2, "end": 1}},
        "holdout": {"start": 2, "end": 3, "trades": 2, "win_rate": 0, "net": "-4.80"},
    }
    scopes, _ = partitions(historical)
    values = capture({"metrics": {"net": "33.00", "payoff": "2", "trades": 4}}, historical, scopes)
    assert values["holdout"]["net"] == "-4.8" and values["holdout"]["payoff"] is None
    assert values["holdout"]["win_rate"] == "0"
    assert "train" not in values and "rolling" not in values
    original_snapshot = dict(
        metrics=dict.fromkeys(
            (
                "trades",
                "total_return",
                "max_drawdown",
                "win_rate",
                "fees",
                "slippage",
                "funding",
                "missing_funding",
            )
        ),
        start=1,
        end=2,
    )
    assert not any("指标明细" in line for line in explanation(original_snapshot))
