"""Closed-bar evidence only. Each detector returns a named structural reference."""

from math import isfinite

from ..analysis.config import DEFAULT as ANALYSIS
from ..analysis.config import VERSION as ANALYSIS_VERSION
from ..archive import boundary
from ..market import STEPS, SYMBOL
from .config import DEFAULT, MODES, NAMES
from .continuity import basis


def admit(a, at, p=DEFAULT, *, quality_only=False):
    return check_frames(a, at, p, "正式", "live", ANALYSIS.version, quality_only)


def check_frames(a, at, p, mode, freshness, version, quality_only=False):
    if (
        a["symbol"] != SYMBOL
        or a["exchange"] != "BingX"
        or a["preview"]
        or a["mode"] != mode
        or a["data_source"] != "BingX REST"
        or a["algorithm_version"] != ANALYSIS_VERSION
        or a["config_version"] != version
        or not a["analysis_validity"]
        or a["missing"]
        or a["freshness"] != freshness
        or a["as_of"] > at
    ):
        return "分析来源、版本或有效性异常"
    f = a["frames"]
    if set(f) != set(STEPS):
        return "缺少周期"
    for k, frame in f.items():
        end = boundary(k, at)
        if (
            not frame["analysis_validity"]
            or frame["data_quality"] != "已确认连续"
            or frame["timeframe"] != k
            or frame["preview"]
            or frame["symbol"] != SYMBOL
            or frame["data_source"] != "BingX REST"
            or frame["algorithm_version"] != a["algorithm_version"]
            or frame["config_version"] != a["config_version"]
            or frame["mode"] != mode
            or len(frame["series"]) < p.recent
            or len(frame["candles"]) < p.recent
            or frame["indicators"]["time"] != frame["candles"][-1]["time"]
            or frame["as_of"] != a["as_of"]
            or frame["latest_confirmed_candle_time"] != end
            or not end <= frame["available_at"] <= a["as_of"]
            or not frame["data_version"]
            or not frame["input_hash"]
            or any(
                bar["time"] != end - (len(frame["candles"]) - j) * STEPS[k]
                for j, bar in enumerate(frame["candles"])
            )
            or any(
                not ev["time"] + STEPS[k] <= ev["confirmed_at"] <= a["as_of"]
                for group in ("breaks", "failed", "pivots")
                for ev in frame["market_structure"].get(group, [])
            )
            or frame["candles"][-1]["time"] + STEPS[k] != end
        ):
            return k + " 数据未确认、争议或时间错位"
        q = frame["indicators"]
        if (
            any(
                not isinstance(q.get(key), (int, float)) or not isfinite(q[key])
                for key in (
                    "close",
                    "atr",
                    "rvol",
                    "adx",
                    "rsi",
                    "hist",
                    "plusDI",
                    "minusDI",
                    "ema9",
                    "ema21",
                    "ema50",
                    "superDir",
                    "bbLow",
                    "bbHigh",
                )
            )
            or min(q["atr"], q["close"], q["rvol"]) <= 0
            or any(frame["series"][-2].get(name) is None for name in ("hist", "rsi", "rvol"))
            or q != frame["series"][-1]
            or q["close"] != frame["candles"][-1]["close"]
        ):
            return k + " 指标无效"
    if quality_only:
        return None
    if a["critical_conflict"] or {1, -1} <= {
        f[k]["trend"]["direction"] for k in ("1w", "1d", "4h", "1h")
    }:
        return "关键周期冲突"
    for k, frame in f.items():
        if not 0 <= frame["volatility"]["rank"] < p.extreme:
            return k + " 极端波动"
    return None


def near(frame, d, price, cutoff):
    key = "support_zones" if d > 0 else "resistance_zones"
    valid = [
        z
        for z in frame[key]
        if z["active"]
        and z["formed_available_at"] <= z["available_at"] <= cutoff
        and d * (price - z["center"]) > 0
    ]
    return min(valid, key=lambda z: abs(z["center"] - price), default=None)


def recent(frame, field, d, n):
    events = frame["market_structure"][field]
    if events:
        x = events[-1]
        if (
            x["direction"] == d
            and frame["candles"][-n]["time"] <= x["time"]
            and x["confirmed_at"] <= frame["as_of"]
        ):
            return x
    return None


def trend(f, d, p):
    h = f["1h"]
    i = h["indicators"]
    event = recent(h, "breaks", d, p.recent)
    if (
        all(
            f[k]["trend"]["direction"] == d and f[k]["trend_strength"] >= p.strength
            for k in ("4h", "1h")
        )
        and h["market_structure"]["direction"] == d
        and i["adx"] >= p.adx
        and d * (i["plusDI"] - i["minusDI"]) > 0
        and d * i["hist"] > 0
        and h["trend"]["stack"] == i["superDir"] == d
        and abs(i["close"] - i["ema21"]) <= p.stretch * i["atr"]
        and event
        and event["type"] == "BOS"
        and i["rvol"] >= p.rvol
    ):
        return f"1h BOS {event['price']}，ADX {i['adx']:.2f}，DI、均线及趋势同向"


def pullback(f, d, p):
    m = f["15m"]
    i = m["indicators"]
    z = near(m, d, i["close"], m["as_of"])
    fib = m["market_structure"]["fibonacci"]
    old = m["series"][-2]
    if (
        all(f[k]["trend"]["direction"] == d for k in ("4h", "1h"))
        and z
        and fib
        and fib["available_at"] <= m["as_of"]
        and d * (fib["prices"][1] - fib["prices"][0]) > 0
        and min(abs(x["price"] - i["close"]) for x in fib["levels"]) <= p.retrace * i["atr"]
        and max(abs(i["close"] - i["ema21"]), abs(z["center"] - i["close"])) <= p.retrace * i["atr"]
        and i["rvol"] > old["rvol"]
        and all(d * (i[k] - old[k]) > 0 for k in ("rsi", "hist"))
        and all(f[k]["market_structure"]["direction"] == d for k in ("15m", "5m"))
    ):
        return f"15m 回撤靠近 EMA21 {i['ema21']:.2f} 与已确认回撤位，量能及动量恢复"


def breakout(f, d, p):
    m = f["15m"]
    i = m["indicators"]
    b = recent(m, "breaks", d, 2)
    if b and b["volume_confirmed"] and not recent(m, "failed", d, 2):
        bar = m["candles"][-1]
        last = b["time"] == bar["time"]
        test = bar["low" if d > 0 else "high"]
        if d * (i["close"] - b["price"]) >= p.breakout * i["atr"] and (
            (last and i["rvol"] >= p.burst)
            or (not last and abs(test - b["price"]) <= p.breakout * i["atr"])
        ):
            return f"15m 放量突破摆动边界 {b['price']}" + (
                "，回踩保持" if not last else "，收盘确认"
            )


def ranging(f, d, p):
    m = f["15m"]
    i = m["indicators"]
    x = i["close"]
    z = near(m, d, x, m["as_of"])
    other = near(m, -d, x, m["as_of"])
    if (
        z
        and other
        and min(z["role_touches"], other["role_touches"]) >= 2
        and abs(x - z["center"]) <= p.retrace * i["atr"]
        and abs(other["center"] - z["center"]) >= p.max_stop * i["atr"]
        and m["market_structure"]["direction"] == 0
        and i["adx"] < p.flat
        and f["1h"]["indicators"]["adx"] < p.flat
        and m["volatility"]["phase"] != "扩张"
        and i["rvol"] < p.burst
        and d * (i["rsi"] - 50) <= p.rsi - 50
        and d * (x - i["bbLow" if d > 0 else "bbHigh"]) <= p.band * i["atr"]
    ):
        return f"区间两侧各至少两次验证，RSI {i['rsi']:.1f} 靠近布林边界"


def reversal(f, d, p):
    m = f["15m"]
    b = recent(m, "failed", -d, 3)
    change = recent(f["5m"], "breaks", d, 3)
    if (
        not b
        or not change
        or change["type"] != "CHoCH"
        or change["time"] < b["time"] + STEPS["15m"]
    ):
        return None
    div = {
        x["indicator"]
        for x in m["divergences"]
        if x["status"] == "已确认"
        and x["confirmed_at"] <= m["as_of"]
        and x["type"].endswith("底背离" if d > 0 else "顶背离")
        and x["time"] >= m["candles"][-p.recent]["time"]
    }
    if (
        div.intersection({"rsi", "macd"})
        and m["indicators"]["rvol"] >= p.rvol
        and d * (m["indicators"]["close"] - b["price"]) > 0
    ):
        return f"15m 假突破收回 {b['price']}，{'/'.join(sorted(div))} 背离，随后5m CHoCH"
    return None


def resonance(f, d, p):
    agreement = sum(
        w for k, w in zip(STEPS, ANALYSIS.weights, strict=True) if f[k]["trend"]["direction"] == d
    )
    if (
        agreement >= 100 * p.consensus
        and all(f[k]["trend"]["direction"] == d for k in ("4h", "1h", "30m", "15m"))
        and f["1h"]["market_structure"]["direction"] == d
        and f["15m"]["indicators"]["hist"] * d > 0
        and f["5m"]["indicators"]["rvol"] >= p.rvol
        and f["1m"]["trend"]["direction"] != -d
    ):
        return f"同向权重 {agreement}%，1h结构、15m动量和5m成交量确认"


DETECTORS = (trend, pullback, breakout, ranging, reversal, resonance)


DETECTOR_REQUIREMENTS = (
    "4h/1h 同向趋势、1h BOS、动量与量能的组合条件未同时满足",
    "15m 回撤区、均线距离、动量与量能恢复的组合条件未同时满足",
    "15m 确认突破、量能及收盘越界或回踩保持的组合条件未同时满足",
    "15m 区间两侧验证、区间宽度、低趋势强度与布林边界的组合条件未同时满足",
    "15m 假突破收回、已确认背离及随后 5m CHoCH 的组合条件未同时满足",
    "周期同向权重、1h 结构、15m 动量与 5m 量能的组合条件未同时满足",
)


def explain_gate(trace, name, side, state, reason):
    if trace is not None and name in NAMES and type(side) is int and side in (1, -1):
        trace.setdefault(name, {})[side] = dict(side=side, state=state, reason=reason)


def detect(a, p=DEFAULT, trace=None):
    f = a["frames"]
    m = f["15m"]
    short = f["5m"]
    q = short["indicators"]
    t = short["latest_confirmed_candle_time"]
    x = q["close"]
    atr = m["indicators"]["atr"]
    found = []
    for j, algorithm in enumerate(DETECTORS):
        for d in (1, -1):
            evidence = algorithm(f, d, p)
            if not evidence:
                explain_gate(trace, NAMES[j], d, "strategy", DETECTOR_REQUIREMENTS[j])
                continue
            z = near(m, d, x, a["as_of"])
            other = near(m, -d, x, a["as_of"])
            if not z or not other or d * (x - z["center"]) > p.max_stop * atr:
                explain_gate(
                    trace,
                    NAMES[j],
                    d,
                    "strategy",
                    "缺少已确认的两侧结构区" if not z or not other else "同侧结构参照距离超限",
                )
                continue
            edge = z["low" if d > 0 else "high"]
            if j == 2:
                level = m["market_structure"]["breaks"][-1]["price"]
                edge = min(edge, level) if d > 0 else max(edge, level)
            confirmed = (
                d * (x - short["candles"][-1]["open"]) > 0
                and d * q["hist"] > 0
                and q["rvol"] >= p.rvol
                and short["trend"]["direction"] != -d
            )
            found.append(
                dict(
                    name=NAMES[j],
                    basis=basis(j, f, d, z, other, p),
                    side=d,
                    mode=MODES[j],
                    anchor=x,
                    edge=edge,
                    atr=atr,
                    zone=[z["low"], z["high"]],
                    touches=z["role_touches"],
                    room=other["low" if d > 0 else "high"],
                    signal=t,
                    confirmed=confirmed,
                    expires=t + p.ttl[j] * 60000,
                    evidence=evidence,
                    condition="5m同向实体、MACD柱同向、RVOL≥"
                    + str(p.rvol)
                    + "且趋势不反向；入区后再等新5m收盘确认",
                    warning="逆主要趋势，存在额外风险"
                    if f["4h"]["trend"]["direction"] == -d
                    else "",
                )
            )
    return found
