from itertools import combinations

from ..market import STEPS
from .config import GROUPS
from .regime import sign


def combine(frames, p):
    weights = dict(zip(STEPS, p.weights, strict=True))
    valid = {i: x for i, x in frames.items() if x["analysis_validity"]}
    missing = [i for i in STEPS if i not in valid]
    coverage = sum(weights[i] for i in valid)
    ready = coverage >= p.minimum and not set(p.required).intersection(missing)
    sides = {i: x["trend"]["direction"] for i, x in valid.items()}
    score = sum(weights[i] * sides[i] * x["trend_strength"] / 100 for i, x in valid.items())
    groups = {
        name: sign(sum(weights[i] * sides[i] for i in keys if i in sides))
        if any(i in sides for i in keys)
        else None
        for name, keys in GROUPS.items()
    }
    conflicts = [
        f"{a}与{b}方向相反"
        for a, b in combinations(groups, 2)
        if groups[a] and groups[b] == -(groups[a] or 0)
    ]
    label = (
        "数据不足"
        if not ready
        else "周期冲突"
        if conflicts
        else "中性震荡"
        if abs(score) < 15
        else "多周期" + ("强势" if abs(score) >= 45 else "") + ("偏多" if score > 0 else "偏空")
    )

    def consensus(votes):
        if not coverage:
            return None
        return round(sum(weights[i] * v for i, v in votes.items() if v is not None) / coverage, 4)

    matched = []
    for a, b in combinations(valid, 2):
        for key in ("support_zones", "resistance_zones"):
            for x in valid[a][key][:3]:
                for y in valid[b][key][:3]:
                    lo = max(x["low"], y["low"])
                    hi = min(x["high"], y["high"])
                    if x["active"] and y["active"] and lo <= hi:
                        matched.append(dict(type=x["type"], periods=[a, b], low=lo, high=hi))
    messages = [f"{label}，有效权重 {coverage}%"]
    for name, keys in GROUPS.items():
        messages.append(
            name
            + " · "
            + "，".join(
                i
                + " "
                + (
                    "不可用"
                    if i not in valid
                    else valid[i]["trend"]["label"] + " / " + valid[i]["market_structure"]["state"]
                )
                for i in keys
            )
        )
    if "4h" in valid:
        item = valid["4h"]
        messages += item["analysis_reasons"][1:]
        for key in ("support_zones", "resistance_zones"):
            z = next((z for z in item[key] if z["active"]), None)
            if z:
                messages.append(
                    f"4h {z['type']}区域 {z['low']:.1f}–{z['high']:.1f}（{'、'.join(z['reasons'])}）"
                )
    warnings = conflicts + [i + " " + r for i, x in frames.items() for r in x["risk_warnings"]]
    return dict(
        direction=label,
        analysis_validity=ready,
        trend_score=round(score, 3) if ready else None,
        weight_coverage=coverage,
        evidence_coverage=round(
            sum(weights[i] * x["evidence_coverage"] for i, x in valid.items()) / 100, 2
        ),
        missing=missing,
        groups=groups,
        conflicts=conflicts,
        short_countertrend=bool(groups["主要"] and groups["短期"] == -groups["主要"]),
        direction_agreement=consensus(sides),
        momentum_agreement=consensus(
            {i: {"偏强": 1, "偏弱": -1}.get(x["momentum"], 0) for i, x in valid.items()}
        ),
        structure_agreement=consensus(
            {i: x["market_structure"]["direction"] for i, x in valid.items()}
        ),
        overlaps=matched,
        analysis_reasons=messages,
        risk_warnings=warnings,
        summary="。".join(messages + warnings),
    )
