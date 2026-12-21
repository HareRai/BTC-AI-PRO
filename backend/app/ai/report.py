"""Causal, private read-only evidence and server-owned Chinese report templates."""

import json
import math
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..analysis.api import engine
from ..archive import now
from ..backtest.jobs import DONE
from ..market import STEPS, SYMBOL
from ..monitor.store import transaction
from ..strategy.config import NAMES, RISK_VERSION, VERSION
from ..strategy.lifecycle import TERMINAL
from ..strategy.repository import dump, records
from .provider import PROMPT_VERSION

SCHEMA: Literal["ai-report-1"] = "ai-report-1"
SNAPSHOT = "ai-snapshot-1"
TTL = 10_000
ITEMS = {
    "price": ("price",),
    "premiumIndex": ("markPrice", "indexPrice", "lastFundingRate", "nextFundingTime"),
    "ticker": ("priceChangePercent", "highPrice", "lowPrice", "volume", "quoteVolume"),
    "depth": ("bids", "asks"),
}
CONDITIONS = (
    "同向趋势延续，等待量价与结构确认",
    "趋势内回调，等待支撑或阻力企稳",
    "确认收盘突破关键结构，检查成交量与剩余空间",
    "有明确上下界，等待边界反应",
    "关键区突破失败后收回，等待反向确认",
    "多周期同向且短周期入场条件得到确认",
)
FRAME = (
    "data_quality",
    "analysis_validity",
    "latest_confirmed_candle_time",
    "available_at",
    "market_regime",
    "trend",
    "volatility",
    "indicators",
    "market_structure",
    "support_zones",
    "resistance_zones",
    "analysis_reasons",
    "risk_warnings",
)


def clean(value, depth=0):
    # Only existing program output; never trust arbitrary objects, non-finite numbers or large trees.
    if depth >= 8:
        return None
    if isinstance(value, dict):
        return {str(k)[:80]: clean(v, depth + 1) for k, v in list(value.items())[:96]}
    if isinstance(value, (list, tuple)):
        return [clean(x, depth + 1) for x in value[:24]]
    if isinstance(value, str):
        return "".join(c for c in value[:320] if c.isprintable())
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    return None


def hashes(value):
    return sha256(dump(value).encode("utf-8")).hexdigest()


def fields(data, keys):
    return {k: clean(data.get(k)) for k in keys}


def copy_backtest(sql, key):
    if not key:
        return None
    row = (
        sql("SELECT state,report,checksum FROM backtest_run WHERE id=?", (key,)).mappings().first()
    )
    if not row or row["state"] != DONE or not row["report"]:
        raise LookupError
    raw = json.loads(row["report"])
    metrics = fields(
        raw.get("metrics", {}),
        (
            "trades",
            "total_return",
            "max_drawdown",
            "win_rate",
            "profit_factor",
            "avg_r",
            "fees",
            "slippage",
            "funding",
            "missing_funding",
        ),
    )
    if not metrics["trades"]:
        for name in ("win_rate", "avg_r", "profit_factor"):
            metrics[name] = None
    source = raw.get("config", {})
    holdout = raw.get("validation", {}).get("holdout") or {}
    return dict(
        checksum=row["checksum"],
        dataset=raw.get("dataset"),
        version=raw.get("version"),
        versions=fields(raw, ("strategy", "risk", "rules", "indicators", "engine")),
        start=source.get("start"),
        end=source.get("end"),
        metrics=metrics,
        holdout=fields(holdout, ("start", "end", "trades", "return_rate", "max_drawdown")),
        limits=clean(raw.get("limits", [])),
        quality=clean(raw.get("quality")),
    )


def decision_state(s, at, sql):
    risks = [
        dict(x)
        for x in sql(
            "SELECT id,code,level,at FROM monitor_risk WHERE recovered IS NULL ORDER BY level DESC,id DESC LIMIT 20"
        ).mappings()
    ]
    tickets = records(sql, at, limit=6, active=True)
    return risks, [r for r in tickets if r["state"] not in TERMINAL]


def snapshot(s, backtest_id=None):
    before = guard_state(s, now())
    a = engine.run(s.c)
    health = s.c.status()
    items = {k: s.c.item(k) for k in ITEMS}
    ready = False
    reasons = ["等待策略状态复核"]
    candidates: list = []
    versions = {}
    risks: list = []
    tickets: list = []
    at = now()
    with transaction(s.db, False) as sql:
        historical = copy_backtest(sql, backtest_id)
    if s.lock.acquire(timeout=0.15):
        try:
            stamp = now()
            status = s.summary()
            versions = dict(config=s.p.version)
            with transaction(s.db, False) as sql:
                risks, tickets = decision_state(s, stamp, sql)
            current = s.c.status()
            ready = bool(
                status["ready"]
                and a.get("analysis_validity")
                and not a.get("preview")
                and not a.get("critical_conflict")
                and current["valid"]
                and current["session"] == health["session"]
                and not any(x["level"] >= 4 for x in risks)
                and stamp - at < TTL
            )
            reasons = clean(status["reasons"]) or []
            candidates = status["candidates"] if ready else []
        finally:
            s.lock.release()
    market = {
        k: dict(
            time=x.get("time"),
            received=x.get("received"),
            source=x.get("source"),
            state=x.get("state", "unavailable"),
            values=fields(x["data"], ITEMS[k])
            if x.get("state") in ("live", "delayed")
            and isinstance(x.get("data"), dict)
            and isinstance(x.get("time"), int)
            and 0 < x["time"] <= at
            else None,
        )
        for k, x in items.items()
    }
    book = market["depth"]["values"]
    if book:
        market["depth"]["values"] = {
            "best_bid": (book.get("bids") or [[None]])[0][0],
            "best_ask": (book.get("asks") or [[None]])[0][0],
        }
    market["openInterest"] = dict(
        time=None,
        received=None,
        source="BingX REST",
        state="unavailable",
        values=None,
        reason="持仓量单位未核实",
    )
    if not market["price"]["values"]:
        ready = False
        reasons = [*reasons, "最新成交价格不可用"]
    if not ready and not reasons:
        reasons = ["风控或行情尚未通过核验"]
    if not ready:
        tickets, candidates = [], []
    active = [
        dict(
            state=r["state"],
            updated=r["updated"],
            **fields(
                r["snapshot"],
                (
                    "id",
                    "name",
                    "side",
                    "expires",
                    "signal",
                    "market",
                    "condition",
                    "cancel",
                    "plan",
                    "risk",
                    "score",
                    "grade",
                    "validation",
                ),
            ),
        )
        for r in tickets
    ]
    strategy = [
        dict(
            name=name,
            condition=condition,
            candidates=[
                fields(x, ("side", "confirmed", "condition", "evidence", "warning", "expires"))
                for x in candidates
                if x.get("name") == name
            ],
        )
        for name, condition in zip(NAMES, CONDITIONS, strict=True)
    ]
    frames = {k: fields(a["frames"].get(k, {}), FRAME) for k in STEPS}
    quality = fields(
        a,
        (
            "analysis_validity",
            "critical_conflict",
            "conflicts",
            "missing",
            "direction",
            "trend_score",
            "direction_agreement",
            "weight_coverage",
            "preview",
        ),
    )
    data_at = min(at, int(a.get("as_of") or at))
    value = dict(
        schema_version=SNAPSHOT,
        symbol=SYMBOL,
        source="BingX 公开行情",
        data_as_of=data_at,
        collected_at=at,
        analysis_at=a.get("analysis_time"),
        strategy_version=VERSION,
        indicator_version=a.get("algorithm_version"),
        risk_version=RISK_VERSION,
        analysis_config=a.get("config_version"),
        versions=versions,
        health=fields(health, ("asOf", "state", "session", "connection", "pending", "lastPing")),
        market=market,
        frames=frames,
        quality=quality,
        risks=risks,
        active=active,
        strategies=strategy,
        strategy_ready=ready,
        strategy_reasons=reasons,
        backtest=historical,
        anchor=guard_state(s, now()),
    )
    value["expires_at"] = min(
        at + TTL,
        *(r["expires"] for r in active if isinstance(r["expires"], int)),
        at + TTL,
    )
    value["coherent"] = before == value["anchor"]
    if not value["coherent"]:
        value.update(
            active=[], strategy_ready=False, strategy_reasons=["采样期间行情或风控变化，请刷新"]
        )
        for rule in value["strategies"]:
            rule["candidates"] = []
    value["snapshot_id"] = hashes(value)
    return value


def guard_state(s, at):
    h = s.c.status()
    with transaction(s.db, False) as sql:
        risks, tickets = decision_state(s, at, sql)
        last_event = sql("SELECT coalesce(max(seq),0) FROM strategy_event").scalar()
        rev = sql("SELECT coalesce(max(id),0) FROM analysis_versions").scalar()
    return dict(
        session=h["session"],
        state=h["state"],
        risks=[x["id"] for x in risks],
        tickets=[[r["snapshot"]["id"], r["state"]] for r in tickets],
        event=last_event,
        revision=rev,
        profile=s.p.version,
        configured=hashes(s.profile.model_dump(mode="json")) if s.profile is not None else None,
        assessed=bool(s.assessed),
        observed_age_ok=0 <= at - s.observed <= TTL,
    )


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_.:-]{0,63}$")
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=4000)


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    report_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    provider: Literal["local", "mock", "openai"]
    model: str | None = Field(max_length=128)
    generated_at: int = Field(gt=0)
    data_as_of: int = Field(gt=0)
    expires_at: int = Field(gt=0)
    schema_version: Literal["ai-report-1"] = SCHEMA
    prompt_version: str = Field(min_length=1, max_length=60)
    sections: list[Section] = Field(min_length=1, max_length=64)
    validation_status: Literal["rule", "verified", "fallback"]
    source_references: list[str] = Field(min_length=1, max_length=64)
    fallback_reason: str | None = Field(max_length=80)


def display(v):
    if v is None or v == "" or v == [] or v == {}:
        return "不可用"
    if v is True:
        return "是"
    if v is False:
        return "否"
    return dump(v) if isinstance(v, (dict, list, tuple)) else str(v)


def section(key, title, *parts):
    return Section(id=key, title=title, text=("。".join(parts).strip("。") + "。")[:4000])


def narrative(v):
    out = []
    q = v["quality"]
    market = v["market"]
    price = market["price"]["values"] or {}
    ticker = market["ticker"]["values"] or {}
    index = market["premiumIndex"]["values"] or {}
    depth = market["depth"]["values"] or {}
    out.append(
        section(
            "overview",
            "市场概况",
            f"BingX BTC/USDT 永续：最新成交 {display(price.get('price'))}，标记价 {display(index.get('markPrice'))}，指数价 {display(index.get('indexPrice'))}",
            f"24 小时涨跌幅 {display(ticker.get('priceChangePercent'))}，最高/最低 {display(ticker.get('highPrice'))} / {display(ticker.get('lowPrice'))}",
            f"成交量 {display(ticker.get('volume'))}；成交额 {display(ticker.get('quoteVolume'))}；最优买/卖 {display(depth.get('best_bid'))} / {display(depth.get('best_ask'))}",
            f"资金费率（比例） {display(index.get('lastFundingRate'))}；持仓量不可用：单位未核实",
        )
    )
    out.append(
        section(
            "trend",
            "综合趋势与周期冲突",
            f"趋势 {display(q['direction'])}，综合分 {display(q['trend_score'])}（非胜率）",
            f"方向一致度 {display(q['direction_agreement'])}，关键冲突 {display(q['critical_conflict'])}",
            "周期冲突：" + ("；".join(map(str, q["conflicts"] or [])) or "未记录"),
        )
    )
    bull, bear = [], []
    for period in STEPS:
        f = v["frames"][period]
        tr = f["trend"] or {}
        if f["analysis_validity"]:
            if tr.get("direction") == 1:
                bull.append(period)
            elif tr.get("direction") == -1:
                bear.append(period)
        ind = (f["indicators"] or {}) if f["analysis_validity"] else {}
        vol = f["volatility"] or {}
        evidence = f["analysis_reasons"] or []
        zones = []
        for label, group in (("支撑", "support_zones"), ("阻力", "resistance_zones")):
            for zone in (f[group] or [])[:2]:
                if f["analysis_validity"] and zone.get("active"):
                    zones.append(f"{label} {display(zone.get('low'))}–{display(zone.get('high'))}")
        structure = (f["market_structure"] or {}) if f["analysis_validity"] else {}
        observed = "；".join(zones) or "暂无已验证关键区域"
        out.append(
            section(
                "frame:" + period,
                period + " 已收盘分析",
                f"数据 {display(f['data_quality'])}；状态 {display(f['market_regime'])}；方向 {display(tr.get('state', tr.get('direction')))}",
                f"波动 {display(vol.get('level'))}；相对成交量 {display(ind.get('rvol'))}；RSI {display(ind.get('rsi'))}；ADX {display(ind.get('adx'))}；ATR {display(ind.get('atr'))}",
                f"结构依据：{display((structure.get('breaks') or [None])[-1])}；{observed}",
                "；".join(map(str, evidence + (f["risk_warnings"] or [])))
                or "没有进一步已确认依据",
            )
        )
    out.extend(
        [
            section(
                "bull", "多头有利因素", "同向周期：" + ("、".join(bull) or "暂无经确认的多头周期")
            ),
            section(
                "bear", "空头有利因素", "同向周期：" + ("、".join(bear) or "暂无经确认的空头周期")
            ),
        ]
    )
    for i, rule in enumerate(v["strategies"]):
        possible = rule["candidates"]
        current = (
            "；".join(
                f"{'做多' if c['side'] == 1 else '做空'}候选，确认 {display(c['confirmed'])}，{display(c['evidence'])}"
                for c in possible
            )
            if possible
            else "没有可引用的已评估候选"
        )
        out.append(section(f"strategy:{i}", rule["name"], rule["condition"], current))
    for i, item in enumerate(v["active"]):
        out.append(
            section(
                f"ticket:{i}",
                "已有策略单 · " + display(item["name"]),
                f"生命周期 {item['state']}，有效期 UTC 毫秒 {display(item['expires'])}，策略单 ID {item['id']}",
                f"程序确认条件 {display(item['condition'])}；原始计划 {display(item['plan'])}",
                f"既有风险结果 {display(item['risk'])}；评分 {display((item['score'] or {}).get('total'))}，不是胜率",
                "只引用原策略快照，触价不表示真实成交",
            )
        )
    out.append(
        section(
            "risk",
            "风险与策略状态",
            ("存在已有有效策略单，请回到策略页核验" if v["active"] else "观望，暂无有效策略"),
            "；".join(map(str, v["strategy_reasons"])) or "无额外拒绝原因记录",
            "当前风险："
            + (
                "；".join(f"{r['code']}（{r['level']}级）" for r in v["risks"])
                or "无已记录活动事件；不表示无风险"
            ),
        )
    )
    if v["backtest"]:
        h = v["backtest"]
        m = h["metrics"]
        out.append(
            section(
                "backtest",
                "历史模拟与样本限制",
                f"历史覆盖（UTC 毫秒）{h['start']}–{h['end']}；模拟交易 {display(m['trades'])}；总收益率（比例）{display(m['total_return'])}；最大回撤 {display(m['max_drawdown'])}",
                f"手续费 {display(m['fees'])}；滑点 {display(m['slippage'])}；资金费 {display(m['funding'])}；缺失结算 {display(m['missing_funding'])}",
                (
                    "零交易或样本不足，不能估计胜率或盈利能力"
                    if not m["trades"]
                    else f"样本内历史胜率 {display(m['win_rate'])}；不代表未来盈利概率"
                ),
                f"独立样本结果 {display(h['holdout'])}；历史模拟并非真实交易",
            )
        )
    out.extend(
        [
            section(
                "observe",
                "后续观察",
                "等待已收盘证据、周期冲突缓解和风控复核，若数据缺失或过期保持观望",
            ),
            section(
                "limits",
                "数据质量与有效期",
                f"行情连接 {display(v['health']['state'])}；不可用周期 {display(q['missing'])}",
                "未收盘或预热不足数据不用于策略确认",
                f"分析时间 UTC 毫秒 {v['data_as_of']}；报告有效期 {v['expires_at']}",
            ),
            section(
                "conclusion",
                "综合结论",
                "量化结论只解释现有结果。没有有效策略时不生成可交易计划，不承诺盈利",
            ),
        ]
    )
    return out


def ordered(sections, order):
    ids = [x.id for x in sections if x.id.startswith(("frame:", "strategy:"))]
    if order is None:
        return sections
    if len(order) != len(ids) or set(order) != set(ids):
        raise ValueError("invalid_order")
    # Preserve risk/limitations and overall document structure; reorder only within each group.
    by_id = {x.id: x for x in sections}
    frames = iter(by_id[i] for i in order if i.startswith("frame:"))
    strategies = iter(by_id[i] for i in order if i.startswith("strategy:"))
    return [
        next(frames)
        if x.id.startswith("frame:")
        else next(strategies)
        if x.id.startswith("strategy:")
        else x
        for x in sections
    ]


def make_report(v, provider="local", model=None, order=None, reason=None, at=None):
    sections = ordered(narrative(v), order)
    return Report(
        report_id=hashes(
            [v["snapshot_id"], SCHEMA, PROMPT_VERSION, provider, model, order, reason]
        ),
        snapshot_id=v["snapshot_id"],
        provider=provider,
        model=model,
        generated_at=at or v["collected_at"],
        data_as_of=v["data_as_of"],
        expires_at=v["expires_at"],
        prompt_version=PROMPT_VERSION,
        sections=sections,
        validation_status="fallback" if reason else ("rule" if provider == "local" else "verified"),
        source_references=[x.id for x in sections],
        fallback_reason=reason,
    )


class LocalRuleProvider:
    def explain(self, value):
        return make_report(value)
