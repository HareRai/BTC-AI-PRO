"""Deterministic text contract against the independent recorded SQLite facts."""

import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

import pytest
from check_phase7 import verify
from phase7_body_oracle import normalize_body, verify_backtest_body
from phase7_metric_verify import checked_metric_event

ARTIFACT = (
    Path(__file__).resolve().parents[2]
    / "docs/acceptance/evidence/v07/metric-completeness/continuous-v3-original.zip"
)
ORIGINAL = "f3a76b63c9c6c2dba0bcb9d24108f91988282df7"


@pytest.fixture(scope="module")
def artifact():
    with ZipFile(ARTIFACT) as bundle:
        return bundle.read("soak.jsonl"), bundle.read("verified.json")


@pytest.fixture
def control(artifact):
    return next(
        row
        for line in io.BytesIO(artifact[0])
        if (row := json.loads(line))["event"] == "replay_report"
    )


def acceptance(row):
    checked_metric_event(row)
    for provider in ("local", "mock"):
        verify_backtest_body(
            row[f"metric_{provider}_text"], row["metric_source"], row["persisted"], provider
        )


def test_strict_original_on_shallow_ci(artifact, tmp_path, capsys, monkeypatch):
    # Only the history lookup is replaced in this unit test, since CI checkouts
    # may be shallow. The real --verify-archived command separately checks Git.
    assert hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() == (
        "d8f5be947baa418ed5aa24f53c78a765c3fa6b4d57b219b86c07047032d9025c"
    )
    boot = json.loads(artifact[0].splitlines()[0])
    monkeypatch.setattr(
        "check_phase7.archived_hashes", lambda commit: boot["sha"] if commit == ORIGINAL else {}
    )
    raw = tmp_path / "soak.jsonl"
    raw.write_bytes(artifact[0])
    verify(raw, ORIGINAL, archived=True)
    assert capsys.readouterr().out.encode() == artifact[1]


@pytest.mark.parametrize("provider", ["local", "mock"])
def test_legal_boundaries_and_equivalent_decimal_precision(control, provider):
    field = f"metric_{provider}_text"
    text = control[field].replace("。", "。\r\n  \t")
    text = text.replace("总收益率（比例）0.0", "总收益率（比例）0.00000")
    control[field] = normalize_body(text)
    acceptance(control)


ALTER = [
    ("extra-at-end", r"$", "保证未来盈利 100%。"),
    ("extra-at-start", r"^", "变更状态：已确认可交易。"),
    ("extra-inside", r"；总收益率", "；历史胜率 90%；总收益率"),
    (
        "contradiction-next-sentence",
        r"历史模拟并非真实交易。",
        "历史模拟并非真实交易。已真实交易。",
    ),
    ("missing-risk-sentence", r"零交易，不能估计胜率或盈利能力。", ""),
    ("risk-negation", r"不能估计胜率", "能估计胜率"),
    ("proof-disclaimer", r"不代表未来盈利概率", "代表未来盈利概率"),
    ("duplicated-count", r"模拟交易 0；", "模拟交易 0；模拟交易 99；"),
    (
        "duplicate-extra-details",
        r"历史模拟并非真实交易。",
        "历史模拟并非真实交易。指标明细[full]。",
    ),
    ("end-time", r"(全区间（UTC 毫秒）\d+–)\d+", r"\g<1>1797465600001"),
    ("start-time", r"(全区间（UTC 毫秒）)\d+(–)", r"\g<1>1797422400001\2"),
    ("unsupported-time-zone", r"UTC 毫秒", "JST 毫秒"),
    (
        "unsupported-iso-date",
        r"(全区间（UTC 毫秒）)\d+–\d+",
        r"\g<1>2027-01-01T00:00:00Z–2027-01-02T00:00:00Z",
    ),
    ("shifted-time-utc", r"(全区间（UTC 毫秒）)1797422400000", r"\g<1>1797454800000"),
    ("lost-rolling-status", r"滚动测试：未提供可核验窗口数据。", ""),
    ("invented-benchmark", r"历史模拟并非真实交易。", "历史模拟并非真实交易。基准收益 18%。"),
    ("nonempty-windows-without-source", "滚动测试：未提供可核验窗口数据", "滚动测试窗口 1"),
    ("conflicting-full-count", "模拟交易 0", "模拟交易 1"),
    ("invented-zero-transaction-percent", r"(全区间历史胜率（比例）)不可用", r"\g<1>0.9"),
    ("changed-source-unit", r"总收益率（比例）", "总收益率（USDT）"),
    ("numeric-precision-change", r"总收益率（比例）0\.0", "总收益率（比例）0.00000000000001"),
    ("empty-extra-sentence", r"历史模拟并非真实交易。", "历史模拟并非真实交易。。"),
    ("layout-confusable", r"总收益率", "总收\u200b益率"),
]


@pytest.mark.parametrize(
    ("name", "pattern", "substitution"), ALTER, ids=[item[0] for item in ALTER]
)
def test_closed_body_mutations(control, name, pattern, substitution):
    for kind in ("local", "mock"):
        k = f"metric_{kind}_text"
        control[k], matched = re.subn(pattern, substitution, control[k], count=1)
        assert matched == 1, name
    with pytest.raises(AssertionError):
        acceptance(control)


@pytest.mark.parametrize("field", ["start", "end", "trades", "win_rate"])
def test_persisted_display_mismatch(control, field):
    control["persisted"]["train"][field] = 1
    with pytest.raises(AssertionError):
        acceptance(control)


def test_time_basis_cannot_move_between_cohorts(control):
    for kind in ("local", "mock"):
        k = f"metric_{kind}_text"
        saved = control["persisted"]["holdout"]
        control[k], matched = re.subn(
            r"(训练段（样本内）（UTC 毫秒）)\d+–\d+",
            rf"\g<1>{saved['start']}–{saved['end']}",
            control[k],
            count=1,
        )
        assert matched == 1
    with pytest.raises(AssertionError, match="unexpected/missing"):
        acceptance(control)
