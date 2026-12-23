"""Cohort provenance and immutable legacy report regressions."""

import json

import pytest
from test_ai_reports import get
from test_ai_reports import owner as owner
from test_strategy import AT
from test_strategy import runner as runner

from app.ai import report
from app.monitor.store import transaction

TRAIN_START = AT - 900_000
TRAIN_END = AT - 600_000
TEST_START = AT - 300_000


def study(*, research=True):
    packed = {
        "config": {"start": TRAIN_START, "end": AT, "profile": {"capital": "secret-fixture"}},
        "metrics": {"trades": 12, "win_rate": 0.75, "total_return": 0.08, "max_drawdown": 0.04},
        "validation": {},
    }
    if research:
        packed["validation"] = {
            "table": {
                "train": {"start": TRAIN_START, "end": TRAIN_END, "trades": 4, "return_rate": 0.01},
                "validation": {
                    "start": TRAIN_END,
                    "end": TEST_START,
                    "trades": 5,
                    "return_rate": -0.02,
                },
                "holdout": {
                    "start": TEST_START,
                    "end": AT,
                    "trades": 3,
                    "return_rate": 0.03,
                    "drawdown": 0.06,
                    "profile": {"capital": "secret-fixture"},
                },
            },
            "walk": [{"start": TRAIN_START}, {"start": TRAIN_END}],
            "walk_mean": 0.05,
            "walk_trades": 6,
        }
    return packed


def save_study(runner, raw, key="fixture"):
    with transaction(runner.db) as sql:
        sql(
            """INSERT INTO backtest_run
                 (id,signature,data_version,commit_sha,config,state,created,finished,report,checksum)
               VALUES (?,?, 'v', 'c', '{}','已完成',?, ?, ?, 'checksum')""",
            (key, key, AT, AT, json.dumps(raw)),
        )


def explain(client, key="fixture"):
    report_value = get(client, "local?backtest_id=" + key)["report"]
    return next(item["text"] for item in report_value["sections"] if item["id"] == "backtest")


def test_actual_synthetic_report_labels_full_win_rate_outside_train(owner, runner):
    client, _, _ = owner
    save_study(runner, study())
    text = explain(client)
    assert "全区间历史胜率（比例）0.75" in text
    assert "样本内历史胜率" not in text
    assert "训练段（样本内）" in text and "模拟交易 4；收益率（比例）0.01" in text
    assert "验证段" in text and "模拟交易 5；收益率（比例）-0.02" in text
    assert "留出段（样本外）" in text and "模拟交易 3；收益率（比例）0.03" in text
    assert "最大回撤（比例）0.06" in text
    assert "滚动测试窗口 2；窗口累计模拟交易 6；窗口平均收益率（比例）0.05" in text
    assert text.count("胜率（比例）不可用") == 3
    assert "滚动胜率未提供" in text
    narrative, details = text.split("指标明细[full]", 1)
    assert narrative.count("0.75") == 1
    scopes = details.split("指标明细[")
    assert "win_rate 胜率（比例）=0.75；" in scopes[0]
    assert all("win_rate 胜率（比例）=0.75" not in line for line in scopes[1:])
    assert "secret-fixture" not in text


@pytest.mark.parametrize(
    "rates", [{"trades": 0, "win_rate": 0.75}, {"trades": 4, "win_rate": None}]
)
def test_no_research_never_fills_missing_cohorts_from_full(owner, runner, rates):
    client, _, _ = owner
    raw = study(research=False)
    raw["metrics"].update(rates)
    save_study(runner, raw)
    text = explain(client)
    assert "全区间历史胜率（比例）不可用" in text
    assert text.count("未提供可核验分段数据") == 3
    assert "滚动测试：未提供可核验窗口数据" in text
    assert ("零交易，不能估计胜率" in text) == (rates["trades"] == 0)
    assert "0.75" not in text


def test_historical_report_identity_and_bytes_unchanged(owner):
    client, _, _ = owner
    raw = get(client, "local")["report"]
    raw["sections"].append(
        {
            "id": "backtest",
            "title": "历史模拟与样本限制",
            "text": "历史覆盖。样本内历史胜率 0.75；不代表未来盈利概率。历史模拟并非真实交易。",
        }
    )
    raw["source_references"].append("backtest")
    original = json.dumps(raw, ensure_ascii=False)
    fixed = report.read_report(original).model_dump()
    assert fixed["report_id"] == raw["report_id"] and fixed["snapshot_id"] == raw["snapshot_id"]
    assert fixed["generated_at"] == raw["generated_at"] and fixed["expires_at"] == raw["expires_at"]
    assert fixed["sections"][:-1] == raw["sections"][:-1]
    assert "全区间历史胜率 0.75" in fixed["sections"][-1]["text"]
    assert "样本内历史胜率 0.75" in original


def test_saved_snapshots_with_only_holdout_remain_readable(owner, runner):
    old = {
        "start": TRAIN_START,
        "end": AT,
        "metrics": {
            "trades": 1,
            "win_rate": 1,
            "total_return": 0.01,
            "max_drawdown": 0,
            "fees": None,
            "slippage": None,
            "funding": None,
            "missing_funding": None,
        },
        "holdout": {"start": TEST_START, "end": AT, "trades": 0},
    }
    v = report.snapshot(runner)
    v["backtest"] = old
    item = next(item.text for item in report.make_report(v).sections if item.id == "backtest")
    assert "全区间历史胜率（比例）1" in item
    assert "留出段（样本外）" in item and "模拟交易 0；收益率（比例）不可用" in item
