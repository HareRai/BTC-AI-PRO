"""Recheck durable conditions against closed bars, never replay setup triggers."""

from ..analysis.config import DEFAULT as ANALYSIS
from ..market import STEPS
from .config import NAMES


def reversal_keys(m, d, cutoff):
    return [
        [x["indicator"], x["type"], x["time"], x.get("first")]
        for x in m["divergences"]
        if x["indicator"] in ("rsi", "macd")
        and x["status"] == "已确认"
        and x["confirmed_at"] <= m["as_of"]
        and x["type"].endswith("底背离" if d > 0 else "顶背离")
        and x["time"] >= cutoff
    ]


def basis(j, frames, d, z, other, p):
    """Freeze the original thesis. Later new zones cannot move its boundary."""
    m = frames["15m"]
    refs = dict(version=p.lifecycle[j])
    if j == 2:
        br = m["market_structure"]["breaks"][-1]
        refs.update(level=br["price"], bar=br["time"])
    elif j == 3:
        lower, upper = (z, other) if d == 1 else (other, z)
        refs.update(low=lower["low"], high=upper["high"])
    elif j == 4:
        refs.update(
            level=m["market_structure"]["failed"][-1]["price"],
            divergences=reversal_keys(m, d, m["candles"][-p.recent]["time"]),
        )
    return refs


def following(f, d, ref, p):
    return (
        any(f[k]["trend"]["direction"] == -d for k in ("4h", "1h"))
        or f["1h"]["market_structure"]["direction"] == -d
    )


def pullback(f, d, ref, p):
    return any(f[k]["trend"]["direction"] == -d for k in ("4h", "1h")) or (
        f["15m"]["market_structure"]["direction"] == -d
    )


def breakout(f, d, ref, p):
    m = f["15m"]
    return (
        d * (m["indicators"]["close"] - ref["level"]) <= 0
        or m["market_structure"]["direction"] == -d
        or any(
            x["direction"] == d and x["price"] == ref["level"] and x["time"] >= ref["bar"]
            for x in m["market_structure"]["failed"]
        )
    )


def ranging(f, d, ref, p):
    m = f["15m"]
    return (
        m["volatility"]["phase"] == "扩张"
        or m["market_structure"]["direction"] != 0
        or not ref["low"] <= m["indicators"]["close"] <= ref["high"]
    )


def reversal(f, d, ref, p):
    m = f["15m"]
    keys = reversal_keys(m, d, 0)
    return (
        d * (m["indicators"]["close"] - ref["level"]) <= 0
        or f["5m"]["market_structure"]["direction"] == -d
        or not any(k in keys for k in ref["divergences"])
    )


def resonance(f, d, ref, p):
    agreement = sum(
        w for k, w in zip(STEPS, ANALYSIS.weights, strict=True) if f[k]["trend"]["direction"] == d
    )
    return (
        any(f[k]["trend"]["direction"] != d for k in ("4h", "1h", "30m", "15m"))
        or f["1h"]["market_structure"]["direction"] != d
        or agreement < 100 * p.consensus
    )


CHECKS = (following, pullback, breakout, ranging, reversal, resonance)
REASONS = (
    "主要趋势或小时结构反转",
    "主要趋势或回调结构反转",
    "原突破边界失守或突破结构反转",
    "原区间突破、结构转向或波动扩张",
    "反转关键位失守、短线结构反转或原背离失效",
    "关键方向、小时结构或同向权重不再共振",
)


def invalidation(t, frames, p):
    j = NAMES.index(t["name"])
    ref = t["basis"]
    if ref["version"] != p.lifecycle[j]:
        return "持续规则版本变更"
    if CHECKS[j](frames, t["side"], ref, p):
        return REASONS[j]
    return None
