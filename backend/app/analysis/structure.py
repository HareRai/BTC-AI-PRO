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
    """Replay in confirmation order. A changed band is a new testable version."""
    if not pts[-1]["atr"]:
        return []
    seeds: dict[int, list] = {}

    def seed(j, price, label, available):
        seeds.setdefault(j, []).append((price, label, available))

    for x in m["pivots"]:
        seed(x["confirmation_index"], x["price"], x["label"], x["confirmed_at"])
    for event in m["breaks"]:
        seed(event["index"], event["price"], event["type"], event["confirmed_at"])
    end = len(rows) - 1
    for n in (21, 50, 200):
        if pts[-1].get(f"ema{n}"):
            seed(end, pts[-1][f"ema{n}"], f"EMA{n}", rows[-1]["available"])
    for name, r in anchors.items():
        for key, label in (("high", "高"), ("low", "低")):
            seed(end, float(r[key]), name + label, r["available"])
    bands: list[dict] = []
    seen = 0
    for j, (r, q) in enumerate(zip(rows, pts, strict=True)):
        seen = max(seen, r["available"])
        atr = q["atr"]
        if not atr:
            continue
        if (q["rvol"] or 0) >= 2:
            seed(j, q["close"], "放量收盘", seen)
        for z in bands:
            hit = float(r["low"]) <= z["high"] and float(r["high"]) >= z["low"]
            if r["time"] < z["available_at"]:
                z["historical_touches"] += int(hit)
                z["inside"] = hit
                continue
            role = z["role"]
            delta = role * (q["close"] - z["center"])
            if delta < -z["radius"] - p.break_atr * atr:
                z.update(
                    role=-role,
                    active=False,
                    inside=False,
                    role_touches=0,
                    retest=False,
                    flips=z["flips"] + 1,
                    last_confirmed=seen,
                    available_at=seen,
                )
                z["events"].append(dict(kind="flip", time=r["time"], available=seen))
                continue
            if hit and not z["inside"] and delta > 0:
                kind = "touch" if z["active"] else "retest"
                z["events"].append(dict(kind=kind, time=r["time"], available=seen))
                z.update(
                    role_touches=z["role_touches"] + 1,
                    touches=z["touches"] + 1,
                    retest=z["retest"] or not z["active"],
                    active=True,
                    last_confirmed=seen,
                    available_at=seen,
                )
            z["inside"] = hit
        for price, label, stamp in seeds.get(j, []):
            radius = p.radius * atr
            # Only merge with bands already known at this step. Never replay
            # prior touches using a later center, volatility or anchor.
            matches = [z for z in bands if abs(z["center"] - price) <= z["radius"] + radius]
            count = 1 + sum(z["count"] for z in matches)
            center = (price + sum(z["center"] * z["count"] for z in matches)) / count
            lo, hi = center - radius, center + radius
            start = min([j] + [z["start"] for z in matches])
            avail = max([seen, stamp] + [z["available_at"] for z in matches])
            new_role = 1 if q["close"] >= center else -1
            pending = any(not z["active"] or z["role"] != new_role for z in matches)
            reasons = {label}
            for z in matches:
                reasons.update(z["reasons"])
                bands.remove(z)
            historical = sum(
                float(b["low"]) <= hi and float(b["high"]) >= lo for b in rows[start:j]
            )
            bands.append(
                dict(
                    low=lo,
                    high=hi,
                    center=center,
                    radius=radius,
                    timeframe=i,
                    count=count,
                    start=start,
                    seed_formed_at=rows[start]["end"],
                    formed_at=r["end"],
                    formed_available_at=avail,
                    available_at=avail,
                    last_confirmed=avail,
                    role=new_role,
                    active=not pending,
                    inside=False,
                    role_touches=0,
                    touches=0,
                    historical_touches=historical,
                    flips=0,
                    retest=False,
                    reasons=sorted(reasons),
                    events=[],
                )
            )
    for z in bands:
        z["type"] = "支撑" if z.pop("role") == 1 else "阻力"
        z["snapshot_at"] = max(seen, z["available_at"])
        z["status"] = "有效" if z["active"] else "原区域失效，转换待回踩"
        z["strength"] = (
            min(100, 10 * len(z["reasons"]) + 15 * z["role_touches"] + 20 * int(z["retest"]))
            if z["active"]
            else 0
        )
        if z.pop("retest"):
            z["reasons"].append("突破后回踩")
        for key in ("inside", "start", "radius"):
            z.pop(key)
    return sorted(bands, key=lambda z: abs(z["center"] - pts[-1]["close"]))
