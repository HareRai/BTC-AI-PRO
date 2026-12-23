"""Offline template-4 oracle: consume the entire recorded backtest section."""

import re
from decimal import ROUND_HALF_UP, Decimal

from phase7_metric_verify import COHORTS, NUM, expected_metrics, numeric

LABELS = ("训练段（样本内）", "验证段", "留出段（样本外）")


def normalize_body(text):
    """Permit boundary whitespace only; never rewrite spaces inside facts."""
    assert isinstance(text, str)
    return "。".join(segment.strip(" \t\r\n") for segment in text.split("。"))


def verify_backtest_body(text, source, persisted, provider):
    metrics = expected_metrics(source)
    pieces = normalize_body(text).split("。")
    assert pieces[-1] == "" and all(pieces[:-1]), f"{provider}: invalid sentence boundaries"
    sentences = iter(pieces[:-1])

    def reading(prefix, *tokens):
        expected, captures = [], []
        for token in (prefix, *tokens):
            if isinstance(token, tuple):
                name, value = token
                captures.append((name, value))
                expected.append(r"(" + NUM + r"|不可用)")
            else:
                expected.append(re.escape(token))
        actual = next(sentences, "")
        match = re.fullmatch("".join(expected), actual)
        assert match, f"{provider}: unexpected/missing backtest sentence: {prefix}"
        for (name, value), raw in zip(captures, match.groups(), strict=True):
            assert numeric(raw, f"{provider}.{name}") == value, (
                f"{provider}.{name}: {raw} differs from persisted {value}"
            )

    def row(scope):
        saved = persisted[scope]
        values = metrics[scope]
        for name in ("trades", "win_rate"):
            assert numeric(saved[name], f"persisted.{scope}.{name}") == values[name], (
                f"persisted scopes and numeric source disagree for {scope}.{name}"
            )
        return values

    def span(scope, label):
        item = persisted[scope]
        begin, end = item["start"], item["end"]
        assert type(begin) is type(end) is int and 0 < begin < end
        return f"{label}（UTC 毫秒）{begin}–{end}；模拟交易 {item['trades']}；"

    def rate(scope, value, *, percent):
        first = (f"{scope}.win_rate", value)
        if not percent or value is None:
            return (first,)
        rounded = (value * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return first, "（", (f"{scope}.percent", rounded), "%）"

    full = row("full")
    reading(
        span("full", "全区间") + "总收益率（比例）",
        ("full.return_rate", full["return_rate"]),
        "；最大回撤（比例）",
        ("full.drawdown", full["drawdown"]),
    )
    reading(
        "全区间历史胜率（比例）",
        *rate("full", full["win_rate"], percent=False),
        "；不代表未来盈利概率",
    )
    reading(
        "手续费 ",
        ("full.fees", full["fees"]),
        "；滑点 ",
        ("full.slippage", full["slippage"]),
        "；资金费 ",
        ("full.funding", full["funding"]),
        "；缺失结算 ",
        ("full.missing_funding", full["missing_funding"]),
    )
    for scope, label in zip(COHORTS, LABELS, strict=True):
        values = row(scope)
        reading(
            span(scope, label) + "收益率（比例）",
            (f"{scope}.return_rate", values["return_rate"]),
            "；最大回撤（比例）",
            (f"{scope}.drawdown", values["drawdown"]),
            "；胜率（比例）",
            *rate(scope, values["win_rate"], percent=True),
        )
    if "rolling" in metrics:
        values = row("rolling")
        saved = persisted["rolling"]
        assert numeric(saved["windows"], "persisted.rolling.windows") == values["windows"]
        reading(
            f"滚动测试窗口 {saved['windows']}；窗口累计模拟交易 {saved['trades']}；窗口平均收益率（比例）",
            ("rolling.return_rate", values["return_rate"]),
            "；仅合并各测试窗口交易，不等同全区间结果；滚动测试窗口已平仓交易胜率（比例）",
            *rate("rolling", values["win_rate"], percent=True),
        )
    else:
        assert persisted["rolling"] == {"windows": 0, "trades": 0, "win_rate": None}
        reading("滚动测试：未提供可核验窗口数据")
    if full["trades"] == 0:
        reading("零交易，不能估计胜率或盈利能力")
    reading("历史模拟并非真实交易")
    # Numeric detail itself is independently checked in checked_metric_event
    # (which rejects missing, duplicate, unknown or altered fields and units).
    for scope in ("full", *COHORTS, "rolling"):
        if scope in metrics:
            actual = next(sentences, "")
            assert actual.startswith(f"指标明细[{scope}]；"), (
                f"{provider}: missing, out of order, or extraneous detail: {scope}"
            )
    assert next(sentences, None) is None, f"{provider}: extraneous backtest facts"
