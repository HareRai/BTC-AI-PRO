"""Observed prices only. No inference of transactions or realized P&L."""

from decimal import Decimal as D

TERMINAL = ("已归档", "已失效", "已过期", "触及TP3", "触及止损", "事件顺序不确定")
PENDING = ("等待入场", "已进入区间")
PAUSE = "监控暂停"


def advance(ticket, state, at, low, high, bar=None):
    if state in TERMINAL:
        return state
    if at >= ticket["expires"]:
        return "已过期"
    if low is None or high is None:
        return PAUSE
    if state == PAUSE:
        return "事件顺序不确定"
    p = ticket["plan"]
    d = ticket["side"]
    a, b, s = map(D, (p["low"], p["high"], p["stop"]))
    hit_stop = low <= s if d > 0 else high >= s
    if state in PENDING:
        anchor = D(str(ticket["anchor"]))
        if hit_stop or low < anchor - D(p["deviation"]) or high > anchor + D(p["deviation"]):
            return "已失效"
        if (
            state == "已进入区间"
            and bar
            and a <= low <= high <= b
            and bar["time"] >= ticket["entered"]
            and a <= D(str(bar["close"])) <= b
            and d * (bar["close"] - bar["open"]) > 0
            and bar["hist"] * d > 0
            and bar["rvol"] >= ticket["min_volume"]
            and bar["trend"] != -d
        ):
            return "入场条件满足"
        return "已进入区间" if low <= b and high >= a else "等待入场"
    hits = [
        j
        for j, t in enumerate(p["targets"], 1)
        if (high >= D(t) if d > 0 else low <= D(t))
        and (not state.startswith("触及TP") or j > int(state[-1]))
    ]
    if len(hits) + int(hit_stop) > 1:
        return "事件顺序不确定"
    if hit_stop:
        return "触及止损"
    return f"触及TP{hits[0]}" if hits else state


def observe(ticket, state, at, price, bar, minute, updated):
    """Combine the current print and a fully post-event confirmed minute."""
    low = high = price
    if state.startswith(("入场条件满足", "触及TP")) and minute["time"] >= updated:
        # A closed minute and a later print can each reveal a different
        # threshold. Do not overwrite a stop/uncertain result with a target.
        low = min(low, D(str(minute["low"])))
        high = max(high, D(str(minute["high"])))
    return advance(ticket, state, at, low, high, bar)
