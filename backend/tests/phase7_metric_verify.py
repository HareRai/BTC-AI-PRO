"""Independent persisted-vs-displayed oracle for Phase 7 closed backtest evidence."""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation

from app.ai.backtest_metric_contract import METRICS

COHORTS = ("train", "validation", "holdout")
IDS = (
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
WALK_IDS = ("windows", "trades", "wins", "return_rate", "win_rate")
NO_TRADES = {"win_rate", "payoff", "profit_factor", "avg_r"}
HEX = r"[0-9a-f]{64}"
NUM = r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?"


def digest(value):
    raw = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def numeric(value, where):
    if value is None or value == "不可用":
        return None
    assert type(value) in (str, int, float) and re.fullmatch(NUM, str(value)), (
        f"{where}: invalid numeric representation"
    )
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise AssertionError(f"{where}: invalid decimal") from exc
    assert number.is_finite(), f"{where}: nonfinite value"
    return number


def oracle_projection(raw):
    """Record only numeric source data needed for independent replay; no config/payload publication."""
    data = raw["validation"]
    table = data["table"]
    full = {}
    for key in IDS:
        field = {"return_rate": "total_return", "drawdown": "max_drawdown"}.get(key, key)
        assert field in raw["metrics"], f"persisted full.{field} missing"
        full[key] = raw["metrics"][field]
    cohorts = {}
    for scope in COHORTS:
        assert scope in table, f"persisted cohort {scope} missing"
        cohorts[scope] = {}
        for key in IDS:
            assert key in table[scope], f"persisted {scope}.{key} missing"
            cohorts[scope][key] = table[scope][key]
    result = dict(full=full, **cohorts)
    if data["walk"]:
        result["rolling"] = dict(
            windows=len(data["walk"]),
            trades=data["walk_trades"],
            wins=data["walk_wins"],
            return_rate=data["walk_mean"],
            win_rate=data["walk_win_rate"],
        )
    return result


def expected_metrics(source):
    assert {"full", *COHORTS} <= set(source) <= {"full", *COHORTS, "rolling"}, (
        "persisted scope mismatch"
    )
    result = {}
    for scope, raw in source.items():
        ids = WALK_IDS if scope == "rolling" else IDS
        assert set(ids) == raw.keys(), f"persisted {scope}: metric set mismatch"
        values = {key: numeric(raw[key], f"persisted {scope}.{key}") for key in ids}
        count, wins = values["trades"], values["wins"]
        assert count is not None and count >= 0 and count == int(count)
        assert wins is not None and 0 <= wins <= count and wins == int(wins)
        if scope != "rolling":
            losses = values["losses"]
            assert losses is not None and 0 <= losses <= count - wins and losses == int(losses)
        if not count:
            for key in NO_TRADES & values.keys():
                assert values[key] is None, f"persisted {scope}.{key}: zero trades"
        else:
            assert values["win_rate"] == Decimal(str(int(wins) / int(count))), (
                f"persisted {scope}.win_rate: not wins/trades"
            )
        result[scope] = values
    return result


def metric_lines(text):
    found = {}
    for sentence in text.split("。"):
        if not sentence.startswith("指标明细"):
            continue
        fields = sentence.split("；")
        head = re.fullmatch(r"指标明细\[(full|train|validation|holdout|rolling)\]", fields[0])
        assert head, "malformed metric scope"
        scope = head[1]
        assert scope not in found, f"duplicate metric scope {scope}"
        parsed = {}
        for expression in fields[1:]:
            token = re.fullmatch(r"([a-z_]+) (.+)（([^（）]+)）=(.+)", expression)
            assert token, f"{scope}: malformed metric token"
            key, label, unit, raw = token.groups()
            assert key in METRICS, f"{scope}.{key}: unknown metric"
            assert (label, unit) == METRICS[key], (
                f"{scope}.{key}: expected label/unit={METRICS[key]}, actual={(label, unit)}, value={raw}; source=SQLite backtest_run.report"
            )
            assert key not in parsed, f"{scope}.{key}: duplicate metric"
            parsed[key] = numeric(raw, f"{scope}.{key}")
        found[scope] = parsed
    assert found, "missing metric-v3 display evidence"
    return found


def check_displayed(text, expected, provider):
    got = metric_lines(text)
    assert got.keys() == expected.keys(), f"{provider}: displayed scope set differs from persisted"
    for scope, truth in expected.items():
        assert got[scope].keys() == truth.keys(), f"{provider}.{scope}: metric set differs"
        for key, want in truth.items():
            assert got[scope][key] == want, (
                f"{provider}.{scope}.{key}: displayed value differs; expected={want} {METRICS[key][1]}, actual={got[scope][key]} {METRICS[key][1]}; source=SQLite backtest_run.report"
            )
    check_legacy_numbers(text, expected, provider)


def check_legacy_numbers(text, expected, provider):
    """Existing visible values and appended values must both match truth."""
    lines = text.split("。")
    num = rf"({NUM}|不可用)"

    def line(pattern, scope, keys):
        matches = [m for x in lines if (m := re.fullmatch(pattern, x))]
        assert len(matches) == 1, f"{provider}.{scope}: missing or duplicated legacy display"
        for key, raw in zip(keys, matches[0].groups(), strict=True):
            assert numeric(raw, f"{provider}.{scope}.{key}") == expected[scope][key], (
                f"{provider}.{scope}.{key}: legacy displayed value differs; expected={expected[scope][key]} {METRICS[key][1]}, actual={raw} {METRICS[key][1]}; source=SQLite backtest_run.report"
            )

    span = r"（UTC 毫秒）\d+–\d+；模拟交易 \d+；"
    line(
        "全区间" + span + rf"总收益率（比例）{num}；最大回撤（比例）{num}",
        "full",
        ("return_rate", "drawdown"),
    )
    line(
        rf"手续费 {num}；滑点 {num}；资金费 {num}；缺失结算 {num}",
        "full",
        ("fees", "slippage", "funding", "missing_funding"),
    )
    for scope, label in zip(
        COHORTS, ("训练段（样本内）", "验证段", "留出段（样本外）"), strict=True
    ):
        line(
            re.escape(label)
            + span
            + rf"收益率（比例）{num}；最大回撤（比例）{num}；胜率（比例）[^；]+",
            scope,
            ("return_rate", "drawdown"),
        )
    if "rolling" in expected:
        line(
            r"滚动测试窗口 \d+；窗口累计模拟交易 \d+；"
            rf"窗口平均收益率（比例）{num}；.*",
            "rolling",
            ("return_rate",),
        )


def checked_metric_event(row):
    assert row.get("metrics_contract") == "closed-backtest-metrics-v3", (
        "old long-run evidence lacks metric-v3 source and displays; use the original verifier"
    )
    source = row["metric_source"]
    assert row["metric_source_sha256"] == digest(source), "persisted projection digest mismatch"
    assert re.fullmatch(HEX, row["persisted_report_sha256"]), "missing persisted report identity"
    assert re.fullmatch(HEX, row.get("backtest_checksum") or ""), (
        "missing persisted backtest checksum"
    )
    assert re.fullmatch(HEX, row["snapshot_id"]), "missing shared snapshot identity"
    assert (
        row["metric_local_snapshot_id"] == row["metric_mock_snapshot_id"] == row["snapshot_id"]
    ), "Local and Mock do not reference the same immutable snapshot"
    expected = expected_metrics(source)
    assert row["metric_schema_versions"] == ["ai-report-1", "ai-report-1"], "wrong report schema"
    assert row["metric_template_version"] == "btc-report-template-4", "wrong report template"
    assert row["metric_prompt_versions"] == ["btc-evidence-order-1"] * 2, "wrong prompt version"
    trace = row["metric_snapshot_projection"]
    assert trace.keys() == expected.keys(), "snapshot evidence scope mismatch"
    for scope, truth in expected.items():
        assert trace[scope].keys() == truth.keys(), f"{scope}: incorrect snapshot metric set"
        for key, value in truth.items():
            got = numeric(trace[scope][key], f"snapshot.{scope}.{key}")
            assert got == value, (
                f"snapshot.{scope}.{key}: expected {value} {METRICS[key][1]}, "
                f"actual {got} {METRICS[key][1]}; source=SQLite backtest_run.report"
            )
    for kind in ("local", "mock"):
        check_displayed(row["metric_" + kind + "_text"], expected, kind)
    return sum(map(len, expected.values()))
