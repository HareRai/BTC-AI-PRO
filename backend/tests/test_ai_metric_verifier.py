"""Independent evidence checks: typed metric, scope, source, unit, and report identity."""

from copy import deepcopy

import pytest
from phase7_metric_verify import (
    COHORTS,
    IDS,
    checked_metric_event,
    digest,
    oracle_projection,
)

from app.ai.backtest_metric_contract import METRICS

SCOPE_LABELS = dict(zip(COHORTS, ("训练段（样本内）", "验证段", "留出段（样本外）"), strict=True))


def fixture_source():
    full = dict(
        trades=10,
        wins=4,
        losses=4,
        return_rate=0.18,
        drawdown=0.07,
        win_rate=0.4,
        net="64.12",
        payoff=1.25,
        profit_factor=1.5,
        avg_r=0.28,
        fees="4.2",
        slippage="1.3",
        funding="-1.2",
        missing_funding=1,
    )
    train = full | dict(trades=5, wins=3, losses=2, win_rate=0.6, return_rate=0.13)
    valid = full | dict(trades=2, wins=0, losses=2, win_rate=0, return_rate=-0.08)
    hold = full | dict(trades=3, wins=1, losses=1, win_rate=1 / 3, return_rate=0.16)
    rolling = dict(windows=2, trades=3, wins=1, return_rate=0.03, win_rate=1 / 3)
    return dict(full=full, train=train, validation=valid, holdout=hold, rolling=rolling)


def immutable_text(source):
    full = source["full"]
    lines = [
        f"全区间（UTC 毫秒）1000–5000；模拟交易 {full['trades']}；总收益率（比例）{full['return_rate']}；"
        f"最大回撤（比例）{full['drawdown']}",
        f"手续费 {full['fees']}；滑点 {full['slippage']}；资金费 {full['funding']}；"
        f"缺失结算 {full['missing_funding']}",
    ]
    for i, (scope, label) in enumerate(SCOPE_LABELS.items()):
        c = source[scope]
        lines.append(
            f"{label}（UTC 毫秒）{1000 + i}–{2000 + i}；模拟交易 {c['trades']}；"
            f"收益率（比例）{c['return_rate']}；最大回撤（比例）{c['drawdown']}；"
            f"胜率（比例）{c['win_rate'] if c['win_rate'] is not None else '不可用'}"
        )
    if "rolling" in source:
        walk = source["rolling"]
        lines.append(
            f"滚动测试窗口 {walk['windows']}；窗口累计模拟交易 {walk['trades']}；"
            f"窗口平均收益率（比例）{walk['return_rate']}；仅合并各测试窗口交易"
        )
    for scope, row in source.items():
        rendered = "；".join(
            f"{key} {METRICS[key][0]}（{METRICS[key][1]}）={value if value is not None else '不可用'}"
            for key, value in row.items()
        )
        lines.append(f"指标明细[{scope}]；{rendered}")
    return "。".join(lines) + "。"


def event(source=None):
    source = fixture_source() if source is None else source
    return dict(
        metrics_contract="closed-backtest-metrics-v3",
        metric_source=source,
        metric_source_sha256=digest(source),
        persisted_report_sha256="a" * 64,
        backtest_checksum="b" * 64,
        snapshot_id="c" * 64,
        metric_local_snapshot_id="c" * 64,
        metric_mock_snapshot_id="c" * 64,
        metric_snapshot_projection=deepcopy(source),
        metric_schema_versions=["ai-report-1"] * 2,
        metric_template_version="btc-report-template-4",
        metric_prompt_versions=["btc-evidence-order-1"] * 2,
        metric_local_text=immutable_text(source),
        metric_mock_text=immutable_text(source),
    )


def test_independent_persisted_metric_evidence_positive():
    assert checked_metric_event(event()) == 61
    source = fixture_source()
    source.pop("rolling")
    source["validation"].update(
        trades=0, wins=0, losses=0, payoff=None, win_rate=None, profit_factor=None, avg_r=None
    )
    assert checked_metric_event(event(source)) == 56


@pytest.mark.parametrize("provider", ["local", "mock"])
@pytest.mark.parametrize("key", IDS)
def test_mutation_individual_full_scope_metric(provider, key):
    row = event()
    label, unit = METRICS[key]
    attr = f"metric_{provider}_text"
    original = f"{key} {label}（{unit}）={row['metric_source']['full'][key]}"
    row[attr] = row[attr].replace(original, f"{key} {label}（{unit}）=0.0123", 1)
    with pytest.raises(AssertionError, match=rf"{provider}\.full\.{key}"):
        checked_metric_event(row)


@pytest.mark.parametrize("scope", ["train", "validation", "holdout", "rolling"])
@pytest.mark.parametrize("provider", ["local", "mock"])
def test_mutation_cross_scope_return(provider, scope):
    row = event()
    mutated = deepcopy(row["metric_source"])
    mutated[scope]["return_rate"] = mutated["full"]["return_rate"]
    row[f"metric_{provider}_text"] = immutable_text(mutated)
    with pytest.raises(AssertionError, match=rf"{provider}\.{scope}\.return_rate"):
        checked_metric_event(row)


@pytest.mark.parametrize(
    "mutation", ["unit", "missing", "duplicate", "unavailable", "nan", "scope"]
)
def test_reject_invalid_metric_shape_and_numeric_state(mutation):
    row = event()
    text = row["metric_local_text"]
    token = "net 净收益（USDT）=64.12"
    changed = {
        "unit": "net 净收益（比例）=64.12",
        "missing": "",
        "duplicate": f"{token}；{token}",
        "unavailable": "net 净收益（USDT）=不可用",
        "nan": "net 净收益（USDT）=NaN",
        "scope": token,
    }[mutation]
    row["metric_local_text"] = text.replace(token, changed, 1)
    if mutation == "scope":
        row["metric_local_text"] = text.replace("指标明细[holdout]", "指标明细[train]")
    with pytest.raises(AssertionError):
        checked_metric_event(row)


@pytest.mark.parametrize(
    "from_text,to_text",
    [
        ("总收益率（比例）0.18", "总收益率（比例）0.11"),
        ("最大回撤（比例）0.07", "最大回撤（比例）0.90"),
    ],
)
def test_actual_known_legacy_mutations_are_rejected_even_if_both_providers_agree(
    from_text, to_text
):
    row = event()
    for kind in ("local", "mock"):
        col = f"metric_{kind}_text"
        row[col] = row[col].replace(from_text, to_text, 1)
    with pytest.raises(AssertionError, match="legacy displayed value differs"):
        checked_metric_event(row)


@pytest.mark.parametrize(
    "column,value,reason",
    [
        ("metrics_contract", None, "old long-run evidence"),
        ("metric_source_sha256", "0" * 64, "projection digest mismatch"),
        ("backtest_checksum", None, "persisted backtest checksum"),
        ("metric_mock_snapshot_id", "f" * 64, "same immutable snapshot"),
        ("persisted_report_sha256", "bad", "persisted report identity"),
    ],
)
def test_old_evidence_or_broken_source_identity_rejected(column, value, reason):
    row = event()
    if value is None:
        row.pop(column)
    else:
        row[column] = value
    with pytest.raises(AssertionError, match=reason):
        checked_metric_event(row)


def test_oracle_reads_actual_persisted_names_not_report_projections():
    source = fixture_source()
    full = source["full"].copy()
    full["total_return"] = full.pop("return_rate")
    full["max_drawdown"] = full.pop("drawdown")
    raw = {
        "metrics": full,
        "validation": dict(
            table={k: source[k] for k in COHORTS},
            walk=[{}, {}],
            walk_trades=3,
            walk_wins=1,
            walk_mean=0.03,
            walk_win_rate=1 / 3,
        ),
    }
    assert oracle_projection(raw) == source
    del raw["validation"]["table"]["holdout"]["payoff"]
    with pytest.raises(AssertionError, match=r"persisted holdout\.payoff missing"):
        oracle_projection(raw)


@pytest.mark.parametrize(
    "case",
    [
        "infinity",
        "fake_unavailable",
        "zero_unavailable",
        "invented_trade",
        "positive_to_negative",
        "negative_to_positive",
        "scale_100",
        "scope_swap",
        "both_wrong",
        "evidence_and_report",
        "wrong_rounding",
        "wrong_schema",
        "wrong_template",
        "wrong_prompt",
    ],
)
def test_additional_explicit_mutations(case):
    source = fixture_source()
    if case == "fake_unavailable":
        source["train"]["payoff"] = None
    row = event(source)
    name = "metric_local_text"
    if case in ("wrong_schema", "wrong_prompt", "wrong_template"):
        key = {
            "wrong_schema": "metric_schema_versions",
            "wrong_prompt": "metric_prompt_versions",
            "wrong_template": "metric_template_version",
        }[case]
        row[key] = "obsolete"
    elif case in ("scope_swap", "invented_trade", "evidence_and_report", "both_wrong"):
        bad = deepcopy(source)
        if case == "scope_swap":
            bad["train"], bad["holdout"] = bad["holdout"], bad["train"]
        elif case == "invented_trade":
            source["validation"].update(
                trades=0,
                wins=0,
                losses=0,
                win_rate=None,
                payoff=None,
                profit_factor=None,
                avg_r=None,
            )
            row = event(source)
            bad["validation"].update(trades=2, wins=0, losses=2)
        else:
            bad["full"]["net"] = "12.60"
        row[name] = immutable_text(bad)
        if case in ("evidence_and_report", "both_wrong"):
            row["metric_mock_text"] = row[name]
        if case == "evidence_and_report":
            row["metric_snapshot_projection"] = bad
    else:
        old, new = {
            "infinity": ("payoff 平均盈亏比（倍）=1.25", "payoff 平均盈亏比（倍）=Infinity"),
            "fake_unavailable": ("payoff 平均盈亏比（倍）=不可用", "payoff 平均盈亏比（倍）=0"),
            "zero_unavailable": ("win_rate 胜率（比例）=0。", "win_rate 胜率（比例）=不可用。"),
            "positive_to_negative": ("net 净收益（USDT）=64.12", "net 净收益（USDT）=-64.12"),
            "negative_to_positive": ("funding 资金费（USDT）=-1.2", "funding 资金费（USDT）=1.2"),
            "scale_100": ("win_rate 胜率（比例）=0.4", "win_rate 胜率（比例）=40"),
            "wrong_rounding": ("net 净收益（USDT）=64.12", "net 净收益（USDT）=64.1"),
        }[case]
        # The zero-rate entry is followed by the next metric, not a sentence boundary.
        if case == "zero_unavailable":
            old, new = old[:-1] + "；", new[:-1] + "；"
        assert old in row[name]
        row[name] = row[name].replace(old, new, 1)
    with pytest.raises(AssertionError):
        checked_metric_event(row)
