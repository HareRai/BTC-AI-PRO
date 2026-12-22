from copy import deepcopy
from decimal import Decimal as D
from decimal import localcontext

from ..analysis.config import DEFAULT as ANALYSIS
from ..analysis.service import fingerprint
from ..market import STEPS, SYMBOL
from .config import GATES, NAMES, RISK_VERSION, VERSION, Profile, Rules, specification
from .continuity import REASONS
from .risk import levels, scenario
from .signals import admit, detect, explain_gate
from .validation import verify


def score(a, s, r, p):
    f = a["frames"]
    d = s["side"]
    m = f["15m"]
    rank = m["volatility"]["rank"]
    q = f["5m"]["indicators"]
    vote = sum(
        w for k, w in zip(STEPS, ANALYSIS.weights, strict=True) if f[k]["trend"]["direction"] == d
    )
    ratio = float(r["outcomes"][0]["net_rr"])
    items = [
        (vote / 100, f"同向权重 {vote}%"),
        (0.5 if s["warning"] else 1, s["warning"] or s["evidence"]),
        (min(1, s["touches"] / 2), f"区域有效触及 {s['touches']} 次"),
        (float(s["confirmed"]), s["condition"]),
        (
            min(1, q["rvol"] / p.burst) if d * q["hist"] > 0 else 0,
            f"5m RVOL {q['rvol']:.2f}，MACD柱 {q['hist']:.3f}",
        ),
        (min(1, ratio / p.multiples[0]), f"首目标净比 {ratio:.3f}"),
        (1 - rank, f"15m 波动分位 {rank:.1%}"),
    ]
    parts = [
        dict(label=k, weight=w, points=round(w * v, 2), reason=why, deduction=round(w * (1 - v), 2))
        for k, w, (v, why) in zip(GATES, p.weights, items, strict=True)
    ]
    return dict(
        total=round(sum(x["points"] for x in parts), 2),
        parts=parts,
        note="规则质量分，未经回测，非胜率",
    )


def market_check(a, quote, rules, at, p):
    reason = admit(a, at, p)
    if reason:
        raise ValueError(reason)
    if not rules or not 0 <= at - rules["checked"] <= 3600000:
        raise ValueError("合约规则未核实或过期")
    expected = specification(rules["checked"])
    if rules != expected:
        raise ValueError("合约参数不一致")
    if (
        quote["source"] != "BingX WS"
        or quote["state"] != "live"
        or quote["data"]["symbol"] != SYMBOL
        or not 0 <= at - quote["time"] <= p.freshness
        or quote.get("reason")
    ):
        raise ValueError("报价过期或来源异常")
    price = D(str(quote["data"]["price"]))
    if not price.is_finite() or price <= 0:
        raise ValueError("报价异常")
    return price


def build(a, s, quote, rules, at, profile: Profile, p: Rules, funding):
    price = market_check(a, quote, rules, at, p)
    return construct(a, s, quote, rules, at, profile, p, funding, price)


def construct(a, s, quote, rules, at, profile, p, funding, price):
    """Shared arithmetic only. The caller must enforce live or historical admission."""
    f = a["frames"]
    if not s["confirmed"] or s not in detect(a, p) or s["name"] not in profile.enabled:
        raise ValueError("信号未确认或配置不符")
    until = min(s["expires"], s["signal"] + profile.minutes * 60000)
    if not s["signal"] <= at < until or quote["time"] < s["signal"]:
        raise ValueError("信号过期")
    rank = max(x["volatility"]["rank"] for x in f.values())
    if D(str(rank)) * 100 >= profile.max_rank:
        raise ValueError("超过用户波动限制")
    with localcontext() as ctx:
        ctx.prec = 50
        plan = levels(s, p)
        if (
            abs(price - D(str(s["anchor"]))) > plan["deviation"]
            or (price - plan["stop"]) * s["side"] <= 0
        ):
            raise ValueError("价格偏离或失效")
        r = scenario(plan, s["side"], profile)
        verify(plan, s["side"], r, profile)
        grade = score(a, s, r, p)
    versions = {i: v["data_version"] for i, v in f.items()}
    hashes = {i: v["input_hash"] for i, v in f.items()}
    key = fingerprint([SYMBOL, s["signal"], s["name"], s["side"], p.version, hashes])
    risks = [
        "仅供手动参考，触价不代表成交；止损不保证执行，跳价、滑点或强平可能扩大亏损。",
        "账户和保证金档位未知，无法核验强平及实际总风险。",
        *a["conflicts"],
    ]
    if s["warning"]:
        risks.append(s["warning"])
    return dict(
        id=key,
        exchange="BingX",
        symbol=SYMBOL,
        name=s["name"],
        side=s["side"],
        mode=s["mode"],
        basis=deepcopy(s["basis"]),
        status="等待入场",
        min_volume=p.rvol,
        anchor=s["anchor"],
        main="15m",
        confirmation="5m",
        signal=s["signal"],
        expires=until,
        available=max(x["available_at"] for x in f.values()),
        created=at,
        next_check=at + 2000,
        market_time=quote["time"],
        price=price,
        source=quote["source"],
        funding=deepcopy(funding),
        plan=plan,
        risk=r,
        score=grade,
        grade="高风险"
        if s["warning"]
        else "较高风险"
        if rank >= 0.8 or a["conflicts"]
        else "正常观察风险",
        validation="价格、成本、预算与数量已独立核对；未核验强平",
        warnings=risks,
        cancel="超过允许偏离、版本修订、关键冲突、到期或" + REASONS[NAMES.index(s["name"])],
        reason=s["evidence"],
        condition=s["condition"],
        zone=list(s["zone"]),
        room=s["room"],
        stop_basis=f"结构边界 {s['edge']} 外扩 {p.buffer} × ATR {s['atr']}",
        evidence={
            i: dict(
                direction=v["trend"]["label"],
                structure=v["market_structure"]["state"],
                time=v["latest_confirmed_candle_time"],
                available=v["available_at"],
                indicators={
                    k: v["indicators"][k] for k in ("adx", "rsi", "hist", "ema21", "rvol", "atr")
                },
                volatility=v["volatility"]["level"],
            )
            for i, v in f.items()
        },
        algorithm=VERSION,
        config=p.version,
        risk_version=RISK_VERSION,
        analysis=a["algorithm_version"],
        analysis_config=a["config_version"],
        versions=versions,
        input_hash=fingerprint(hashes),
        inputs=hashes,
        contract=rules.copy(),
    )


def choose(a, signals, quote, rules, at, profile, p, funding, trace=None):
    def note(s, state, reason):
        explain_gate(trace, s["name"], s["side"], state, reason)

    denied = []
    if not signals:
        return None, ["缺少有效结构或市场条件"]
    if not profile:
        for s in signals:
            note(s, "risk", "风险参数未配置")
        return None, ["风险参数未配置"]
    for s in signals:
        if s["name"] not in profile.enabled:
            note(s, "disabled", "该策略未在风险配置中启用")
        elif not s["confirmed"]:
            note(s, "strategy", "5m 入场确认未通过：" + s.get("condition", "入场条件未确认"))
    selected = [s for s in signals if s["name"] in profile.enabled and s["confirmed"]]
    if len({s["side"] for s in selected}) > 1:
        for s in selected:
            note(s, "risk", "多空候选冲突")
        return None, ["多空候选冲突"]
    valid = []
    for s in selected:
        try:
            plan = build(a, s, quote, rules, at, profile, p, funding)
            valid.append(plan)
            note(s, "eligible", "候选通过计划检查，未必获选或发布")
        except ValueError as e:
            reason = str(e)
            denied.append(reason)
            note(s, "expired" if reason == "信号过期" else "risk", reason)
    return max(valid, key=lambda x: x["score"]["total"], default=None), denied or (
        [] if valid else ["入场未确认或已筛除"]
    )
