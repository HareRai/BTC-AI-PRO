"""Project backtest statistics without changing their source population."""

import math
import re
from decimal import ROUND_HALF_UP, Decimal

from .backtest_metric_contract import detail

COHORTS = (
    ("train", "训练段（样本内）"),
    ("validation", "验证段"),
    ("holdout", "留出段（样本外）"),
)
LEGACY_LABEL = re.compile(r"(?<=。)样本内历史胜率 (?=[^。；]+；不代表未来盈利概率)")


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _number(value):
    return value if type(value) is int or type(value) is float and math.isfinite(value) else None


def _scope(value):
    raw = _mapping(value)
    start, end = (_count(raw.get(k)) for k in ("start", "end"))
    if start is None or end is None or not 0 < start < end:
        return None
    trades = _count(raw.get("trades"))
    rate = _number(raw.get("win_rate"))
    return dict(
        start=start,
        end=end,
        trades=trades,
        return_rate=_number(raw.get("return_rate")),
        drawdown=_number(raw.get("drawdown", raw.get("max_drawdown"))),
        win_rate=rate if trades and rate is not None and 0 <= rate <= 1 else None,
    )


def partitions(validation):
    """Only read published aggregates; no inference from full-period trades."""
    data = _mapping(validation)
    table = _mapping(data.get("table"))
    scopes = {key: _scope(table.get(key)) for key, _ in COHORTS}
    # Older compatible result payloads may publish the actual holdout alone.
    if scopes["holdout"] is None:
        scopes["holdout"] = _scope(data.get("holdout"))
    walk = data.get("walk")
    if isinstance(walk, list) and walk:
        rolling = dict(
            windows=len(walk),
            trades=_count(data.get("walk_trades")),
            mean_return=_number(data.get("walk_mean")),
        )
        if "walk_win_rate" in data:
            rolling["win_rate"] = _number(data["walk_win_rate"])
    else:
        rolling = None
    return scopes, rolling


def _display(value):
    return str(value) if value is not None else "不可用"


def _win_rate(value, count, *, with_percent=False):
    rate = _number(value)
    if not _count(count) or rate is None or not 0 <= rate <= 1:
        return "不可用"
    if not with_percent:
        return str(rate)
    percent = (Decimal(str(rate)) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rate}（{format(percent.normalize(), 'f')}%）"


def explanation(h):
    m = h["metrics"]
    lines = [
        f"全区间（UTC 毫秒）{_display(h['start'])}–{_display(h['end'])}；"
        f"模拟交易 {_display(m['trades'])}；总收益率（比例）{_display(m['total_return'])}；"
        f"最大回撤（比例）{_display(m['max_drawdown'])}",
        f"全区间历史胜率（比例）{_win_rate(m['win_rate'], m['trades'])}；不代表未来盈利概率",
        f"手续费 {_display(m['fees'])}；滑点 {_display(m['slippage'])}；"
        f"资金费 {_display(m['funding'])}；缺失结算 {_display(m['missing_funding'])}",
    ]
    scopes = h.get("partitions") or {}
    for key, label in COHORTS:
        row = scopes.get(key)
        if key == "holdout" and not row:
            row = _scope(h.get("holdout"))  # Existing saved snapshots, not an inferred cohort.
        if not row:
            lines.append(f"{label}：未提供可核验分段数据")
            continue
        lines.append(
            f"{label}（UTC 毫秒）{row['start']}–{row['end']}；"
            f"模拟交易 {_display(row['trades'])}；收益率（比例）{_display(row['return_rate'])}；"
            f"最大回撤（比例）{_display(row['drawdown'])}；"
            f"胜率（比例）{_win_rate(row['win_rate'], row['trades'], with_percent=True)}"
        )
    rolling = h.get("rolling")
    if rolling:
        rate = (
            "滚动测试窗口已平仓交易胜率（比例）"
            + _win_rate(rolling["win_rate"], rolling["trades"], with_percent=True)
            if "win_rate" in rolling
            else "滚动胜率未提供"
        )
        lines.append(
            f"滚动测试窗口 {rolling['windows']}；窗口累计模拟交易 {_display(rolling['trades'])}；"
            f"窗口平均收益率（比例）{_display(rolling['mean_return'])}；"
            f"仅合并各测试窗口交易，不等同全区间结果；{rate}"
        )
    else:
        lines.append("滚动测试：未提供可核验窗口数据")
    if m["trades"] == 0 and type(m["trades"]) is int:
        lines.append("零交易，不能估计胜率或盈利能力")
    lines.append("历史模拟并非真实交易")
    return lines + detail(h)
