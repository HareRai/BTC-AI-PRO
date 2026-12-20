"""Conservative USDT linear model. Rates are user scenarios, never account facts."""

from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D

from .config import MIN_VALUE, STEP, TICK, Profile, Rules


def price(x, up):
    return D(str(x)).quantize(TICK, rounding=ROUND_CEILING if up else ROUND_FLOOR)


def levels(signal, rules: Rules):
    d = signal["side"]
    a, x = D(str(signal["atr"])), D(str(signal["anchor"]))
    lo = price(x - a * D(str(rules.band)), False)
    hi = price(x + a * D(str(rules.band)), True)
    entry = hi if d == 1 else lo
    stop = price(D(str(signal["edge"])) - d * a * D(str(rules.buffer)), d < 0)
    distance = (entry - stop) * d
    if (
        not a * D(str(rules.min_stop)) <= distance <= a * D(str(rules.max_stop))
        or (lo - stop if d == 1 else stop - hi) <= 0
    ):
        raise ValueError("止损距离异常")
    targets = [price(entry + d * distance * D(str(m)), d < 0) for m in rules.multiples]
    room = signal["room"]
    if room is not None and d * (targets[-1] - D(str(room))) >= 0:
        raise ValueError("结构空间不足")
    if min(lo, stop, *targets) <= 0 or any(
        (b - a) * d <= 0 for a, b in zip([entry, *targets], targets)
    ):
        raise ValueError("目标顺序异常")
    return dict(
        low=lo,
        high=hi,
        entry=entry,
        stop=stop,
        targets=targets,
        distance=distance,
        deviation=D(str(a)) * D(str(rules.deviation)),
        target_basis="数学风险倍数，结构空间限制",
    )


def scenario(plan, d, p: Profile):
    entry, stop = plan["entry"], plan["stop"]
    fee, slip = p.fee / 100, p.slip / 100
    opened = entry * (1 + d * slip)
    funding = opened * p.funding / 100

    def leg(exit_price):
        closed = exit_price * (1 - d * slip)
        raw = d * (exit_price - entry)
        friction = (entry + exit_price) * slip
        return dict(
            gross=raw,
            entry_fee=opened * fee,
            exit_fee=closed * fee,
            entry_slippage=entry * slip,
            exit_slippage=exit_price * slip,
            funding=funding,
            net=raw - friction - (opened + closed) * fee - funding,
        )

    lost = leg(stop)
    unit = -lost["net"]
    if unit <= 0 or lost["gross"] >= 0:
        raise ValueError("无效风险距离")
    quantity = min(
        p.budget / unit,
        p.notional / max(opened, plan["high"]),
        p.capital * p.leverage / max(opened, plan["high"]),
    ).quantize(STEP, rounding=ROUND_FLOOR)
    if quantity < STEP or quantity * min(entry, stop, plan["low"]) < MIN_VALUE:
        raise ValueError("最小数量超过预算")
    parts = [(quantity * n / 100).quantize(STEP, rounding=ROUND_FLOOR) for n in p.shares[:2]]
    parts.append(quantity - sum(parts))
    outcomes = []
    for t, q in zip(plan["targets"], parts, strict=True):
        if q < STEP or q * t < MIN_VALUE:
            raise ValueError("分批数量或名义价值不足")
        r = leg(t)
        if r["net"] <= 0 or r["net"] < p.min_rr * unit:
            raise ValueError("净盈亏比不足")
        outcomes.append(
            dict(
                **r,
                gross_rr=r["gross"] / -lost["gross"],
                net_rr=r["net"] / unit,
                quantity=q,
                partial_net=r["net"] * q,
                full_net=r["net"] * quantity,
            )
        )
    combined = sum(r["partial_net"] for r in outcomes)
    return dict(
        quantity=quantity,
        notional=quantity * opened,
        stop_loss=unit * quantity,
        utilization=quantity * unit / p.budget,
        stop_leg=lost,
        unit_risk=unit,
        outcomes=outcomes,
        combined=combined,
        combined_rr=combined / (unit * quantity),
        shares=p.shares,
        fee_pct=p.fee,
        slip_pct=p.slip,
        funding_pct=p.funding,
        assumptions="手动双边费率与不利滑点，资金费为全期支出情景，未来费率未知，未计收入",
    )
