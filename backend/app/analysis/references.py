"""Geometric references from confirmed swings, never estimates of hidden orders."""


def references(rows, pts, pivots):
    pools = []
    areas = []
    last: dict = {}
    for b in pivots:
        kind = b["kind"]
        a = last.get(kind)
        last[kind] = b
        j = b["confirmation_index"]
        k = b["index"]
        atr = pts[k]["atr"]
        if not atr:
            continue
        s = 1 if kind == "high" else -1
        if a and k - a["index"] >= 5 and abs(a["price"] - b["price"]) <= 0.25 * atr:
            center = (a["price"] + b["price"]) / 2
            pools.append(
                dict(
                    kind="等高参考" if s > 0 else "等低参考",
                    low=center - 0.125 * atr,
                    high=center + 0.125 * atr,
                    first=a["time"],
                    second=b["time"],
                    available_at=max(a["confirmed_at"], b["confirmed_at"]),
                    active=not any(s * (x["close"] - center) > 0.125 * atr for x in pts[j + 1 :]),
                )
            )
        # A confirmed displacement away from a wick is required.
        if s * (b["price"] - pts[j]["close"]) < atr:
            continue
        r = rows[k]
        body = [float(r["open"]), float(r["close"])]
        lo, hi = (max(body), b["price"]) if s > 0 else (b["price"], min(body))
        if hi > lo:
            areas.append(
                dict(
                    kind="供给参考" if s > 0 else "需求参考",
                    low=lo,
                    high=hi,
                    origin=b["time"],
                    available_at=b["confirmed_at"],
                    active=not any(s * (x["close"] - b["price"]) > 0 for x in pts[j + 1 :]),
                )
            )
    fib = None
    if pivots:
        b = pivots[-1]
        # Same-bar extremes have no observable internal ordering.
        a = next(
            (
                x
                for x in reversed(pivots[:-1])
                if x["kind"] != b["kind"] and x["index"] < b["index"]
            ),
            None,
        )
        if (
            a
            and (b["price"] - a["price"]) * (1 if b["kind"] == "high" else -1) > 0
            and not any(x["index"] == b["index"] for x in pivots[:-1])
        ):
            fib = dict(
                start=a["time"],
                end=b["time"],
                prices=[a["price"], b["price"]],
                available_at=max(a["confirmed_at"], b["confirmed_at"]),
                levels=[
                    dict(ratio=r, price=b["price"] + r * (a["price"] - b["price"]))
                    for r in (0.236, 0.382, 0.5, 0.618, 0.786)
                ],
            )
    return dict(liquidity_references=pools, supply_demand=areas, fibonacci=fib)
