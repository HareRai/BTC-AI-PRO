"""Independent checks using adverse filled prices instead of distance minus friction."""

from decimal import Decimal as D
from decimal import localcontext

from ..analysis.config import DEFAULT as ANALYSIS
from ..analysis.service import fingerprint
from ..market import STEPS, SYMBOL
from .config import (
    GATES,
    MIN_VALUE,
    MODES,
    NAMES,
    RISK_VERSION,
    STEP,
    TICK,
    VERSION,
    Profile,
    specification,
)
from .continuity import REASONS, invalidation
from .risk import levels, scenario
from .signals import admit, detect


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
        or (
            (q + STEP) * loss <= p.budget
            and (q + STEP) * max(paid, b) <= min(p.notional, p.capital * p.leverage)
        )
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


class PublicationError(ValueError):
    def __init__(self, code, field):
        self.detail = dict(stage="publication", code=code, field=field, blocking=True)
        super().__init__(f"发布被拒绝 · {code} · {field}")


def same(x, y):
    # A bool must never compare equal to a direction or volume threshold.
    if type(x) is not type(y):
        return False
    if isinstance(y, dict):
        return x.keys() == y.keys() and all(same(x[k], v) for k, v in y.items())
    if isinstance(y, (list, tuple)):
        return len(x) == len(y) and all(same(a, b) for a, b in zip(x, y, strict=True))
    return x == y


def publication(ticket, signals, a, profile, p, at, quote, rule, *, created=None, funding=None):
    """The scheduler supplies a separate decision clock and funding observation."""
    try:
        with localcontext() as ctx:
            ctx.prec = 50
            _check(
                ticket,
                signals,
                a,
                profile,
                p,
                at,
                quote,
                rule,
                at if created is None else created,
                {} if funding is None else funding,
            )
    except PublicationError:
        raise
    except (KeyError, TypeError, ValueError, IndexError, ArithmeticError, AttributeError) as exc:
        raise PublicationError("invalid_input", "snapshot") from exc


def _score(frames, signal, risk, p):
    """Independent reconstruction from verified inputs, including explanations."""
    d = signal["side"]
    vote = sum(
        w
        for k, w in zip(STEPS, ANALYSIS.weights, strict=True)
        if frames[k]["trend"]["direction"] == d
    )
    q = frames["5m"]["indicators"]
    rank = frames["15m"]["volatility"]["rank"]
    ratio = float(risk["outcomes"][0]["net_rr"])
    values = (
        vote / 100,
        0.5 if signal["warning"] else 1,
        min(1, signal["touches"] / 2),
        1.0,
        min(1, q["rvol"] / p.burst) if d * q["hist"] > 0 else 0,
        min(1, ratio / p.multiples[0]),
        1 - rank,
    )
    reasons = (
        f"同向权重 {vote}%",
        signal["warning"] or signal["evidence"],
        f"区域有效触及 {signal['touches']} 次",
        signal["condition"],
        f"5m RVOL {q['rvol']:.2f}，MACD柱 {q['hist']:.3f}",
        f"首目标净比 {ratio:.3f}",
        f"15m 波动分位 {rank:.1%}",
    )
    parts = []
    for label, weight, v, why in zip(GATES, p.weights, values, reasons, strict=True):
        parts.append(
            dict(
                label=label,
                weight=weight,
                points=round(weight * v, 2),
                deduction=round(weight * (1 - v), 2),
                reason=why,
            )
        )
    return dict(
        total=round(sum(item["points"] for item in parts), 2),
        parts=parts,
        note="规则质量分，未经回测，非胜率",
    )


def _check(t, signals, a, profile, p, at, quote, rule, created, funding):
    if not profile or admit(a, at, p):
        raise PublicationError("admission", "analysis")
    frames = a["frames"]
    rank = max(f["volatility"]["rank"] for f in frames.values())
    if D(str(rank)) * 100 >= profile.max_rank:
        raise PublicationError("volatility", "max_rank")
    if (
        not rule
        or not same(rule, specification(rule["checked"]))
        or not 0 <= at - rule["checked"] <= 3600000
    ):
        raise PublicationError("contract", "contract")
    fresh = detect(a, p)
    if not same(signals, fresh):
        raise PublicationError("candidate_mismatch", "signals")
    eligible = [s for s in fresh if s["confirmed"] and s["name"] in profile.enabled]
    if len({s["side"] for s in eligible}) != 1:
        raise PublicationError("missing_or_conflicting", "direction")
    s = next((x for x in eligible if x["name"] == t["name"]), None)
    if not s:
        raise PublicationError("not_confirmed", "name")
    d = s["side"]
    j = NAMES.index(s["name"])
    short = frames["5m"]
    q = short["indicators"]
    closed = short["latest_confirmed_candle_time"]
    condition = f"5m同向实体、MACD柱同向、RVOL≥{p.rvol}且趋势不反向；入区后再等新5m收盘确认"
    if (
        not same(s["anchor"], q["close"])
        or s["signal"] != closed
        or s["expires"] != closed + p.ttl[j] * 60000
        or s["condition"] != condition
        or d * (q["close"] - short["candles"][-1]["open"]) <= 0
        or d * q["hist"] <= 0
        or q["rvol"] < p.rvol
        or short["trend"]["direction"] == -d
    ):
        raise PublicationError("confirmation", "signals")
    expires = closed + 60000 * min(p.ttl[j], profile.minutes)
    price = D(str(quote["data"]["price"]))
    if (
        quote["data"]["symbol"] != SYMBOL
        or quote.get("reason")
        or quote["state"] != "live"
        or quote["source"] != "BingX WS"
        or quote["data"].get("time", quote["time"]) != quote["time"]
        or not s["signal"] <= quote["time"] <= created <= at < expires
        or a["as_of"] > created
        or at - quote["time"] > p.freshness
        or not price.is_finite()
        or price <= 0
    ):
        raise PublicationError("stale_or_invalid", "quote")
    plan = levels(s, p)
    if (
        not same(t.get("plan"), plan)
        or abs(price - D(str(s["anchor"]))) > plan["deviation"]
        or (price - plan["stop"]) * d <= 0
    ):
        raise PublicationError("price_plan", "plan")
    # Reconcile independent cash flows first, including the maximum admissible lot.
    try:
        verify(plan, d, t["risk"], profile)
    except (KeyError, ArithmeticError, TypeError, ValueError) as exc:
        raise PublicationError("risk_reconciliation", "risk") from exc
    risk = scenario(plan, d, profile)
    hashes = {k: v["input_hash"] for k, v in frames.items()}
    warnings = [
        "仅供手动参考，触价不代表成交；止损不保证执行，跳价、滑点或强平可能扩大亏损。",
        "账户和保证金档位未知，无法核验强平及实际总风险。",
        *a["conflicts"],
    ]
    if s["warning"]:
        warnings.append(s["warning"])
    grade = "较高风险" if rank >= 0.8 or a["conflicts"] else "正常观察风险"
    expected = dict(
        id=fingerprint([SYMBOL, s["signal"], s["name"], d, p.version, hashes]),
        name=s["name"],
        side=d,
        mode=MODES[j],
        basis=s["basis"],
        exchange="BingX",
        symbol=SYMBOL,
        algorithm=VERSION,
        config=p.version,
        risk_version=RISK_VERSION,
        analysis=a["algorithm_version"],
        analysis_config=a["config_version"],
        inputs=hashes,
        versions={k: v["data_version"] for k, v in frames.items()},
        input_hash=fingerprint(hashes),
        main="15m",
        confirmation="5m",
        status="等待入场",
        signal=s["signal"],
        available=max(v["available_at"] for v in frames.values()),
        created=created,
        next_check=created + 2000,
        expires=expires,
        market_time=quote["time"],
        source=quote["source"],
        price=price,
        anchor=q["close"],
        min_volume=p.rvol,
        condition=condition,
        reason=s["evidence"],
        zone=s["zone"],
        room=s["room"],
        stop_basis=f"结构边界 {s['edge']} 外扩 {p.buffer} × ATR {s['atr']}",
        cancel="超过允许偏离、版本修订、关键冲突、到期或" + REASONS[j],
        contract=rule,
        funding=funding,
        plan=plan,
        risk=risk,
        score=_score(frames, s, risk, p),
        warnings=warnings,
        grade="高风险" if s["warning"] else grade,
        validation="价格、成本、预算与数量已独立核对；未核验强平",
        evidence={
            k: dict(
                direction=f["trend"]["label"],
                structure=f["market_structure"]["state"],
                time=f["latest_confirmed_candle_time"],
                available=f["available_at"],
                indicators={
                    x: f["indicators"][x] for x in ("adx", "rsi", "hist", "ema21", "rvol", "atr")
                },
                volatility=f["volatility"]["level"],
            )
            for k, f in frames.items()
        },
    )
    for field, value in expected.items():
        if field not in t or not same(t[field], value):
            raise PublicationError("field_mismatch", field)
    if t.keys() != expected.keys():
        raise PublicationError("unexpected_field", "snapshot")
    if invalidation(expected, frames, p):
        raise PublicationError("invalid_thesis", "basis")
