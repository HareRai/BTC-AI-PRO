"""Independent checks using adverse filled prices instead of distance minus friction."""

from decimal import Decimal as D

from .config import MIN_VALUE, STEP, TICK, Profile


def verify(plan, d, r, p: Profile):
    a, b, e, s, t = map(plan.get, ("low", "high", "entry", "stop", "targets"))
    q = r["quantity"]
    if (
        d not in (-1, 1)
        or a > b
        or e != (b if d == 1 else a)
        or len(t) != 3
        or plan["distance"] != abs(e - s)
        or (a - s if d == 1 else s - b) <= 0
        or any(x <= 0 or x % TICK for x in [a, b, s, *t])
        or any((y - x) * d <= 0 for x, y in zip([e, *t], t))
    ):
        raise ValueError("价格或方向校验失败")
    f = p.fee / 100
    u = p.slip / 100
    paid = e * (1 + d * u)

    def pnl(exit_price, leg):
        filled = exit_price * (1 - d * u)
        result = d * (filled - paid) - paid * f - filled * f - paid * p.funding / 100
        if (
            leg["net"] != result
            or leg["gross"] != d * (exit_price - e)
            or leg["entry_fee"] != paid * f
            or leg["exit_fee"] != filled * f
            or leg["entry_slippage"] != abs(e - paid)
            or leg["exit_slippage"] != abs(filled - exit_price)
            or leg["funding"] != paid * p.funding / 100
        ):
            raise ValueError("成本对账失败")
        return result

    loss = -pnl(s, r["stop_leg"])
    risk = loss * q
    if (
        q < STEP
        or q % STEP
        or min(s, a) * q < MIN_VALUE
        or q * paid != r["notional"]
        or q * max(paid, b) > min(p.notional, p.leverage * p.capital)
        or loss != r["unit_risk"]
        or risk != r["stop_loss"]
        or not 0 < risk <= min(p.cap, p.capital * p.risk / 100)
        or r["utilization"] != risk / p.budget
    ):
        raise ValueError("仓位或预算校验失败")
    total = D(0)
    amount = D(0)
    for j, (x, out) in enumerate(zip(t, r["outcomes"], strict=True)):
        gain = pnl(x, out)
        part = out["quantity"]
        expected = (q * p.shares[j] // (100 * STEP)) * STEP if j < 2 else q - amount
        if (
            part != expected
            or part < STEP
            or part * x < MIN_VALUE
            or gain <= 0
            or gain / loss < p.min_rr
            or out["gross_rr"] != abs(x - e) / abs(e - s)
            or out["net_rr"] != gain / loss
            or gain * q != out["full_net"]
            or gain * part != out["partial_net"]
        ):
            raise ValueError("目标收益对账失败")
        total += part * gain
        amount += part
    if (
        amount != q
        or total != r["combined"]
        or total / risk != r["combined_rr"]
        or tuple(r["shares"]) != p.shares
        or (r["fee_pct"], r["slip_pct"], r["funding_pct"]) != (p.fee, p.slip, p.funding)
    ):
        raise ValueError("分批计划对账失败")


def publication(ticket, signals, a, profile, p, at, quote, rule):
    """Last gate inside the write transaction. Never trust a claimed score or risk flag."""
    from decimal import localcontext

    from ..market import SYMBOL
    from .config import RISK_VERSION, VERSION, specification
    from .risk import levels
    from .signals import admit, detect

    s = next(
        (x for x in signals if x["name"] == ticket["name"] and x["side"] == ticket["side"]), None
    )
    if (
        not s
        or not s["confirmed"]
        or not profile
        or s["name"] not in profile.enabled
        or admit(a, at, p)
        or max(D(str(f["volatility"]["rank"])) for f in a["frames"].values()) * 100
        >= profile.max_rank
        or s not in detect(a, p)
        or any(
            x["side"] != s["side"] and x["confirmed"] and x["name"] in profile.enabled
            for x in signals
        )
        or ticket["plan"] != levels(s, p)
        or not ticket["price"].is_finite()
        or abs(ticket["price"] - D(str(s["anchor"]))) > ticket["plan"]["deviation"]
        or ticket["available"] != max(f["available_at"] for f in a["frames"].values())
        or ticket["analysis_config"] != a["config_version"]
        or ticket["inputs"] != {i: f["input_hash"] for i, f in a["frames"].items()}
        or a["as_of"] > ticket["created"]
        or ticket["symbol"] != SYMBOL
        or ticket["exchange"] != "BingX"
        or ticket["algorithm"] != VERSION
        or ticket["risk_version"] != RISK_VERSION
        or ticket["config"] != p.version
        or ticket["versions"] != {i: f["data_version"] for i, f in a["frames"].items()}
        or ticket["analysis"] != a["algorithm_version"]
        or ticket["status"] != "等待入场"
        or not s["signal"] == ticket["signal"] <= ticket["created"] <= at < ticket["expires"]
        or ticket["expires"] != min(s["expires"], s["signal"] + 60000 * profile.minutes)
        or not rule
        or ticket["contract"] != rule
        or rule != specification(rule["checked"])
        or not 0 <= at - rule["checked"] <= 3600000
        or quote["data"]["symbol"] != SYMBOL
        or quote.get("reason")
        or ticket["market_time"] < ticket["signal"]
        or quote["state"] != "live"
        or quote["source"] != "BingX WS"
        or ticket["market_time"] != quote["time"]
        or not 0 <= at - quote["time"] <= p.freshness
        or ticket["price"] != D(str(quote["data"]["price"]))
    ):
        raise ValueError("发布前准入失败")
    with localcontext() as ctx:
        ctx.prec = 50
        verify(ticket["plan"], ticket["side"], ticket["risk"], profile)
