from statistics import median

from .references import references
from .structure import divergences, structure, zones


def sign(x):
    return (x > 0) - (x < 0)


def trend(pts, m):
    q = pts[-1]
    slope = q["ema21"] - pts[-4]["ema21"]
    # Price location, slope, ordering, MACD and Supertrend form ONE family.
    stack = (
        1
        if q["close"] > q["ema9"] > q["ema21"] > q["ema50"] and slope > 0
        else -1
        if q["close"] < q["ema9"] < q["ema21"] < q["ema50"] and slope < 0
        else 0
    )
    di = sign(q["plusDI"] - q["minusDI"])
    macd = sign(q["hist"])
    bias = m["direction"]
    strength = round(min(100, q["adx"] * 2), 2)
    recent = m["breaks"][-1] if m["breaks"] else None
    changing = bool(recent and recent["type"] == "CHoCH" and recent["index"] >= len(pts) - 3)
    aligned = stack and stack == di == q["superDir"] and bias != -stack
    if changing or (not aligned and q["adx"] >= 20):
        label = "趋势转换待确认"
        direction = 0
    elif not aligned or q["adx"] < 20:
        label = "横盘震荡"
        direction = 0
    else:
        direction = stack
        label = ("强势" if q["adx"] >= 30 and macd == stack and bias == stack else "") + (
            "上涨" if stack == 1 else "下跌"
        )
    return dict(
        direction=direction,
        label=label,
        strength=strength,
        slope=slope,
        stack=stack,
        di=di,
        macd=macd,
        histogram_change=q["hist"] - pts[-2]["hist"],
        supertrend=q["superDir"],
        adx=q["adx"],
    )


def volatility(pts, p):
    ranks = {}
    q = pts[-1]
    for key in ("atrPct", "bbWidth", "hv"):
        prev = [x[key] for x in pts[-1 - p.rank_window : -1]]
        if len(prev) < p.rank_window or None in prev or q[key] is None:
            return None
        ranks[key] = sum((v < q[key]) + 0.5 * (v == q[key]) for v in prev) / len(prev)
    rank = median(ranks.values())
    changes = [q[k] / pts[-4][k] - 1 for k in ranks if pts[-4][k]]
    change = median(changes) if changes else 0
    return dict(
        rank=rank,
        percentiles=ranks,
        level="极端波动"
        if rank >= 0.98
        else "高波动"
        if rank >= 0.8
        else "低波动"
        if rank <= 0.2
        else "正常波动",
        phase="扩张" if change >= 0.1 else "收缩" if change <= -0.1 else "平稳",
        change=change,
    )


def volume(pts, m, p):
    q = pts[-1]
    x = q["rvol"]
    label = "无可用量基准" if x is None else "放量" if x >= 1.5 else "缩量" if x <= 0.7 else "常量"
    move = sign(q["close"] - pts[-2]["close"])
    avg = [q[f"vol{n}"] for n in p.volumes]
    return dict(
        state=label + {1: "上涨", -1: "下跌", 0: "平价"}[move],
        rvol=x,
        abnormal=x is not None and x >= 3,
        trend=sign(avg[0] - avg[1]) if None not in avg else None,
        price_volume_divergence=(q["close"] - pts[-6]["close"]) * (q["obv"] - pts[-6]["obv"]) < 0,
        breakout_confirmed=m["breaks"][-1]["volume_confirmed"] if m["breaks"] else None,
    )


def classify(t, v, vol):
    if v["rank"] >= 0.98:
        return "极端波动市场"
    if v["rank"] >= 0.8 and v["phase"] == "扩张":
        return "高波动扩张市场"
    if v["rank"] <= 0.2 and v["phase"] == "收缩" and t["adx"] < 20:
        return "低波动收缩市场"
    if t["label"] == "趋势转换待确认" or (not t["direction"] and vol["abnormal"]):
        return "趋势转换待确认"
    return {1: "上涨趋势市场", -1: "下跌趋势市场", 0: "横盘震荡市场"}[t["direction"]]


def evaluate(i, rows, pts, p, anchors, *, include_zones=True):
    q = pts[-1]
    missing = [k for k, x in q.items() if x is None]
    base = dict(indicators=q, unavailable_fields=missing)
    v = volatility(pts, p)
    required = ["ema9", "ema21", "ema50", "hist", "adx", "rsi", "superDir", "atr"]
    if not v or any(q[k] is None for k in required) or pts[-2]["hist"] is None or not q["atr"]:
        return {
            **base,
            "analysis_validity": False,
            "trend": {"label": "无法判断"},
            "market_regime": "数据不足或异常",
            "analysis_reasons": ["预热不足或指标分母无效"],
            "risk_warnings": ["暂停方向判断"],
        }
    m = structure(rows, pts, p)
    m.update(references(rows, pts, m["pivots"]))
    div = divergences(m, pts, p)
    areas = zones(i, rows, pts, m, p, anchors) if include_zones else []
    t = trend(pts, m)
    vol = volume(pts, m, p)
    level = classify(t, v, vol)
    # Compare only with the prior causal state, never rewrite a former label.
    if len(pts) > p.rank_window + 2 and level not in ("极端波动市场", "趋势转换待确认"):
        prev = pts[:-1]
        old = volatility(prev, p)
        if old and all(prev[-1][k] is not None for k in required) and prev[-2]["hist"] is not None:
            prior = structure(rows[:-1], prev, p)
            if classify(trend(prev, prior), old, volume(prev, prior, p)) != level:
                level = "趋势转换待确认"
    momentum = (
        "偏强"
        if q["rsi"] >= 55 and t["macd"] > 0
        else "偏弱"
        if q["rsi"] <= 45 and t["macd"] < 0
        else "中性或分歧"
    )
    risk = []
    if v["rank"] >= 0.8:
        risk.append("波动处于本周期历史高位")
    if vol["abnormal"]:
        risk.append("成交量异常")
    if missing:
        risk.append("部分指标预热不足或分母无效")
    if t["label"] == "趋势转换待确认":
        risk.append("趋势证据尚未一致")
    if m["direction"] is None:
        risk.append("已确认摆动点不足")
    reasons = [
        f"{i} {t['label']}，EMA排列 {t['stack']:+d}，EMA21 三根变化 {t['slope']:.2f}，ADX {q['adx']:.2f}，DI方向 {t['di']:+d}，Supertrend {q['superDir']:+d}",
        f"{m['state']}，动量{momentum}，RSI {q['rsi']:.2f}，MACD柱 {q['hist']:.3f}，柱变化 {t['histogram_change']:.3f}",
        f"{vol['state']}，RVOL "
        + (f"{q['rvol']:.2f}" if q["rvol"] is not None else "不可用")
        + f"，{v['level']}·{v['phase']}，历史分位 {v['rank']:.1%}",
    ]
    return dict(
        **base,
        analysis_validity=True,
        trend=t,
        trend_strength=t["strength"],
        market_regime=level,
        momentum=momentum,
        volatility=v,
        volume_analysis=vol,
        market_structure=m,
        divergences=div,
        support_zones=[z for z in areas if z["type"] == "支撑"],
        resistance_zones=[z for z in areas if z["type"] == "阻力"],
        analysis_reasons=reasons,
        risk_warnings=risk,
        evidence_coverage=round(100 * (1 - len(missing) / (len(q) - 3)), 2),
    )
