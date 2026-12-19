"""Only closed candles enter this module. Events belong to confirmation bars."""


def structure(rows, points, p):
    highs = [float(r["high"]) for r in rows]
    lows = [float(r["low"]) for r in rows]
    pivots = []
    side: dict = {"high": [], "low": []}
    broken = set()
    events = []
    failed = []
    bias = 0
    wing = p.wing
    available = 0
    for j, r in enumerate(rows):
        available = max(available, r["available"])
        atr = points[j]["atr"]
        if not atr:
            continue
        for kind, values, s in (("high", highs, 1), ("low", lows, -1)):
            if side[kind]:
                ref = side[kind][-1]
                level = ref["price"]
                if (kind, ref["index"]) not in broken and s * (
                    points[j]["close"] - level
                ) > p.break_atr * atr:
                    name = "CHoCH" if bias == -s else "BOS"
                    events.append(
                        dict(
                            type=name,
                            direction=s,
                            index=j,
                            price=level,
                            time=r["time"],
                            confirmed_at=available,
                            reference=ref["time"],
                            volume_confirmed=(points[j]["rvol"] or 0) >= 1.5,
                        )
                    )
                    broken.add((kind, ref["index"]))
                    bias = s
                elif (
                    (kind, ref["index"]) not in broken
                    and s * (values[j] - level) > p.break_atr * atr
                    and s * (points[j]["close"] - level) <= 0
                ):
                    failed.append(
                        dict(
                            type="假突破",
                            direction=s,
                            index=j,
                            time=r["time"],
                            price=level,
                            confirmed_at=available,
                        )
                    )
            k = j - wing
            if k < wing or not points[k]["atr"]:
                continue
            window = values[k - wing : j + 1]
            target = values[k]
            if any(s * (target - x) <= 0 for n, x in enumerate(window) if n != wing):
                continue
            if max(window) - min(window) < p.swing_atr * points[k]["atr"]:
                continue
            prev = side[kind][-1] if side[kind] else None
            label = kind
            if prev:
                label = (
                    "H" if target > prev["price"] else "L" if target < prev["price"] else "E"
                ) + kind[0].upper()
            pivot = dict(
                kind=kind,
                label=label,
                index=k,
                price=target,
                time=rows[k]["time"],
                confirmation_index=j,
                confirmation_bar=r["time"],
                confirmed_at=available,
                status="已确认",
            )
            pivots.append(pivot)
            side[kind].append(pivot)
        if not events and min(map(len, side.values())) >= 2:
            labels = (side["high"][-1]["label"], side["low"][-1]["label"])
            bias = {("HH", "HL"): 1, ("LH", "LL"): -1}.get(labels, 0)
    potential = []
    for kind, values, s in (("high", highs, 1), ("low", lows, -1)):
        for k in range(max(wing, len(rows) - wing), len(rows)):
            if all(s * (values[k] - values[q]) > 0 for q in range(k - wing, len(rows)) if q != k):
                potential.append(
                    dict(kind=kind, index=k, time=rows[k]["time"], price=values[k], status="潜在")
                )
    enough = min(map(len, side.values())) >= 2 or bool(events)
    return dict(
        direction=bias if enough else None,
        state={1: "上涨结构", -1: "下跌结构", 0: "区间震荡结构"}[bias] if enough else "结构不足",
        pivots=pivots,
        potential=potential,
        breaks=events,
        failed=failed,
    )


def divergences(m, pts, p):
    result = []
    for kind, s in (("high", 1), ("low", -1)):
        swings = [x for x in m["pivots"] if x["kind"] == kind]
        candidates = swings[1:] + [x for x in m["potential"] if x["kind"] == kind]
        for b in candidates:
            j = b["index"]
            a = next(
                (r for r in reversed(swings) if p.min_gap <= j - r["index"] <= p.max_gap), None
            )
            if not a or not pts[j]["atr"]:
                continue
            move = (b["price"] - a["price"]) * s
            if abs(move) < 0.25 * pts[j]["atr"]:
                continue
            for key, floor in (
                ("rsi", 3),
                ("macd", 0.05 * pts[j]["atr"]),
                ("obv", pts[j][f"vol{p.volumes[0]}"]),
            ):
                x, y = pts[a["index"]][key], pts[j][key]
                if None in (x, y) or not floor or abs(y - x) < floor or move * (y - x) * s >= 0:
                    continue
                status = b["status"]
                # Regular divergence fails beyond the second extreme. Hidden
                # divergence fails through the earlier trend-defining extreme.
                threshold = b["price"] if move > 0 else a["price"]
                fail = next(
                    (
                        q["time"]
                        for q in pts[b.get("confirmation_index", len(pts)) + 1 :]
                        if s * (q["close"] - threshold) > 0
                    ),
                    None,
                )
                result.append(
                    dict(
                        indicator=key,
                        type=("常规" if move > 0 else "隐藏") + ("顶背离" if s == 1 else "底背离"),
                        first=a["time"],
                        time=b["time"],
                        confirmation_bar=b.get("confirmation_bar"),
                        confirmed_at=b.get("confirmed_at"),
                        values=[x, y],
                        prices=[a["price"], b["price"]],
                        status="已失效" if fail else status,
                        invalidated_bar=fail,
                    )
                )
    return result


def zones(i, rows, pts, m, p, anchors):
    atr = pts[-1]["atr"]
    if not atr:
        return []
    radius = atr * p.radius
    seeds = [
        (x["price"], x["confirmation_index"], x["label"], x["confirmed_at"])
        for x in m["pivots"][-40:]
    ]
    for event in m["breaks"][-10:]:
        seeds.append((event["price"], event["index"], event["type"], event["confirmed_at"]))
    end = len(rows) - 1
    for n in (21, 50, 200):
        val = pts[-1].get(f"ema{n}")
        if val:
            seeds.append((val, end, f"EMA{n}", rows[-1]["available"]))
    for name, r in anchors.items():
        for key, label in (("high", "高"), ("low", "低")):
            seeds.append((float(r[key]), end, name + label, r["available"]))
    for j in range(max(0, end - 60), end + 1):
        if (pts[j]["rvol"] or 0) >= 2:
            seeds.append((pts[j]["close"], j, "放量收盘", rows[j]["available"]))
    clusters: list[list] = []
    for seed in sorted(seeds):
        if not clusters or seed[0] - clusters[-1][0][0] > 2 * radius:
            clusters.append([])
        clusters[-1].append(seed)
    result = []
    for group in clusters:
        center = sum(x[0] for x in group) / len(group)
        lo, hi = center - radius, center + radius
        start = min(x[1] for x in group)
        last = max(x[3] for x in group)
        role = 1 if pts[start]["close"] >= center else -1
        touches = flips = 0
        waiting = inside = False
        retest = False
        for r, q in zip(rows[start + 1 :], pts[start + 1 :], strict=True):
            if role * (q["close"] - center) < -radius - p.break_atr * atr:
                role = -role
                flips += 1
                waiting = True
                inside = False
                retest = False
                last = max(last, r["available"])
                continue
            hit = float(r["low"]) <= hi and float(r["high"]) >= lo
            if hit and not inside and role * (q["close"] - center) > 0:
                touches += 1
                retest = waiting or retest
                waiting = False
                last = max(last, r["available"])
            inside = hit
        reasons = sorted({x[2] for x in group})
        if retest:
            reasons.append("突破后回踩")
        result.append(
            dict(
                low=lo,
                high=hi,
                center=center,
                type="支撑" if role == 1 else "阻力",
                timeframe=i,
                formed_at=rows[start]["end"],
                snapshot_at=max(last, rows[-1]["available"]),
                last_confirmed=last,
                touches=touches,
                flips=flips,
                strength=min(100, 10 * len(reasons) + 15 * touches + 20 * int(retest)),
                active=not waiting,
                status="原区域失效，转换待回踩" if waiting else "有效",
                reasons=reasons,
            )
        )
    return sorted(result, key=lambda z: abs(z["center"] - pts[-1]["close"]))
