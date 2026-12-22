"""Deterministic synthetic trades through the production statistic and report pipeline."""

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest
from test_ai_reports import get, post, until
from test_ai_reports import owner as owner
from test_backtest import cfg
from test_strategy import AT
from test_strategy import runner as runner

from app.ai import api
from app.ai.provider import MockAIProvider
from app.backtest import jobs
from app.backtest.metrics import performance
from app.backtest.validation import design, summarize
from app.monitor.store import transaction

LABELS = {
    "train": "训练段（样本内）",
    "validation": "验证段",
    "holdout": "留出段（样本外）",
}
METRICS = ("trades", "return_rate", "drawdown", "win_rate")


def computed_trades(replay, amounts):
    """Only ledger inputs are synthetic, not the statistics, store or reports."""
    start, end = replay.cfg.start, replay.cfg.end
    capital = replay.book.initial
    total = Decimal(sum(amounts))
    replay.book.balance = capital + total
    replay.book.trades = [
        dict(
            net=Decimal(n),
            gross=Decimal(n),
            entered=start + 1,
            closed=start + 2 + i,
            r=Decimal(n),
            cost=0,
            fees=0,
            slippage=0,
            funding=0,
            ambiguous=False,
        )
        for i, n in enumerate(amounts)
    ]
    replay.curve = [dict(at=start, equity=capital), dict(at=end, equity=capital + total)]


def independently_expected(amounts, capital):
    change = Decimal(sum(amounts)) / capital
    return dict(
        trades=len(amounts),
        return_rate=float(change),
        drawdown=float(max(0, -change)),
        win_rate=sum(n > 0 for n in amounts) / len(amounts) if amounts else None,
    )


def section(report):
    return next(item["text"] for item in report["sections"] if item["id"] == "backtest")


def values(text, label):
    sentence = next(part for part in text.split("。") if part.startswith(label))
    assert "（UTC 毫秒）" in sentence
    data = sentence.split("；")
    words = ("模拟交易 ", "收益率（比例）", "最大回撤（比例）", "胜率（比例）")
    assert len(data) == 5
    out = {}
    for kind, field, prefix in zip(METRICS, data[1:], words, strict=True):
        assert field.startswith(prefix)
        val = field.removeprefix(prefix)
        if kind == "win_rate" and val != "不可用":
            val, display = val.split("（")
            assert display.endswith("%）")
            assert Decimal(display[:-2]) == (Decimal(val) * 100).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        out[kind] = None if val == "不可用" else float(val)
    return out


def store_study(tmp_path, monkeypatch, amounts, *, research=True):
    c = cfg(start=AT - 4000 - 90 * 86400000, end=AT - 4000, research=research)
    books = design(c)
    for replay in books:
        computed_trades(replay, amounts.get(replay.label, []))
    full, _, _ = performance(books[0])
    # enqueue only checks that the configured archive exists; no market file is
    # consumed since the replay ledgers above are deterministic test inputs.
    archive = Path(tmp_path) / "explicit-synthetic-fixture"
    archive.touch()
    monkeypatch.setenv("BTC_HISTORY", str(archive))
    monkeypatch.setenv("BTC_HISTORY_SHA256", "a" * 64)
    monkeypatch.setenv("BTC_GIT_SHA", "b" * 40)
    key = jobs.enqueue(c)
    jobs.store(
        key,
        dict(config=c.model_dump(mode="json"), metrics=full, validation=summarize(books)),
        {"trades": books[0].book.trades},
    )
    return key, c.profile.capital


@pytest.mark.parametrize(
    "train,validation,holdout",
    [
        ([9, -1], [4, 2, -3], [-5, -2, 3]),
        ([-2, -1], [5], [8, 1]),
        ([1, 9], [3], [-1, -4]),
        ([], [1], [-5, -2, 3]),
        ([3, -2], [2], []),
        ([], [], []),
    ],
    ids=[
        "audit-50-versus-33",
        "train-zero",
        "holdout-zero",
        "train-empty",
        "holdout-empty",
        "all-empty",
    ],
)
def test_calculated_values_survive_storage_api_and_both_reports(
    tmp_path,
    monkeypatch,
    owner,
    runner,
    train,
    validation,
    holdout,
):
    client, app, _ = owner
    cohorts = dict(train=train, validation=validation, holdout=holdout)
    trades = train + validation + holdout
    amounts = {**cohorts, "portfolio": trades}
    key, capital = store_study(tmp_path, monkeypatch, amounts)
    stored = jobs.fetch(key)["report"]
    backtest_response = client.get(f"/api/v1/backtests/{key}/validation")
    assert backtest_response.status_code == 200
    assert backtest_response.json()["data"] == stored["validation"]
    local = get(client, "local?backtest_id=" + key)["report"]
    app.state.ai_provider = MockAIProvider()
    job = post(client, "reports", {"snapshot_id": local["snapshot_id"]})["job"]
    mock = get(client, "reports/" + until(client, job)["report_id"])["report"]
    assert mock["provider"] == "mock"
    assert section(mock) == section(local)
    assert "backtest" in local["source_references"] and "backtest" in mock["source_references"]
    with transaction(runner.db, False) as sql:
        snapshot = api.saved_snapshot(sql, local["snapshot_id"])
    parsed = {key_: values(section(local), label) for key_, label in LABELS.items()}
    expected = {key_: independently_expected(ns, capital) for key_, ns in cohorts.items()}
    assert parsed == expected
    assert (
        snapshot["backtest"]["metrics"]["win_rate"]
        == independently_expected(trades, capital)["win_rate"]
    )
    for cohort, want in expected.items():
        assert {k: stored["validation"]["table"][cohort][k] for k in METRICS} == want
        assert {k: snapshot["backtest"]["partitions"][cohort][k] for k in METRICS} == want
    old_report, old_checksum = local, jobs.fetch(key)["checksum"]
    runner.db.engine.dispose()
    api.create_state(app, runner.db)
    reread = get(client, "local?backtest_id=" + key)["report"]
    assert reread == old_report and jobs.fetch(key)["checksum"] == old_checksum


def test_missing_older_data_is_not_filled_from_full(tmp_path, monkeypatch, owner):
    client, _, _ = owner
    key, _ = store_study(tmp_path, monkeypatch, {"portfolio": [3]}, research=False)
    local = get(client, "local?backtest_id=" + key)["report"]
    assert all(f"{label}：未提供可核验分段数据" in section(local) for label in LABELS.values())
    assert "全区间历史胜率（比例）1.0" in section(local)


def test_rolling_win_rate_is_from_test_windows_not_training_or_portfolio(
    tmp_path, monkeypatch, owner
):
    client, _, _ = owner
    amounts = {
        "portfolio": [9],
        "walk/0/train": [7, 8, 9],
        "walk/0/test": [4],
        "walk/1/test": [-7, -1],
    }
    key, _ = store_study(tmp_path, monkeypatch, amounts)
    validation = jobs.fetch(key)["report"]["validation"]
    assert validation["walk"][0]["win_rate"] == 1
    assert validation["walk"][1]["win_rate"] == 0
    assert validation["walk"][2]["win_rate"] is None
    assert validation["walk_wins"] == 1 and validation["walk_trades"] == 3
    assert validation["walk_win_rate"] == 1 / 3
    assert "滚动测试窗口已平仓交易胜率（比例）0.3333333333333333（33.33%）" in section(
        get(client, "local?backtest_id=" + key)["report"]
    )


def test_template_cache_version_does_not_reuse_older_mock_report(tmp_path, monkeypatch, owner):
    from app.ai import report

    client, app, _ = owner
    app.state.ai_provider = MockAIProvider()
    key, _ = store_study(tmp_path, monkeypatch, {"portfolio": [1], "train": [1]})
    local = get(client, "local?backtest_id=" + key)["report"]

    def generate():
        job = post(client, "reports", {"snapshot_id": local["snapshot_id"]})["job"]
        return get(client, "reports/" + until(client, job)["report_id"])["report"]

    with monkeypatch.context() as before:
        before.setattr(api, "TEMPLATE_VERSION", "btc-report-template-2")
        before.setattr(report, "TEMPLATE_VERSION", "btc-report-template-2")
        old = generate()
    current = generate()
    assert old["snapshot_id"] == current["snapshot_id"]
    assert old["report_id"] != current["report_id"]
    assert get(client, "reports/" + old["report_id"])["report"] == old
