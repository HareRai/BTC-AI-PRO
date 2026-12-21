"""Alerts are observations, independent from the engine's publication gates."""

import json
from decimal import Decimal as D
from typing import Literal

from pydantic import Field, model_validator

from ..market import STEPS, number
from ..strategy.repository import dump, records
from .delivery import enqueue
from .store import Model, get, put


class Rule(Model):
    name: str = Field(min_length=1, max_length=48, pattern=r"^[^\x00-\x1f\x7f]+$")
    source: Literal["price", "markPrice", "indexPrice"] = "price"
    mode: Literal["above", "below", "up", "down", "rise", "fall"]
    target: str = Field(pattern=r"^[0-9]{1,10}(\.[0-9]{1,8})?$", max_length=19)
    window: int = Field(default=300, ge=60, le=86400)
    cooldown: int = Field(default=300, ge=0, le=86400)
    repeat: bool = False
    enabled: bool = True
    expires: int | None = Field(default=None, gt=0, lt=2**53)

    @model_validator(mode="after")
    def valid(self):
        if D(self.target) <= 0 or self.mode in ("fall", "rise") and D(self.target) > 100:
            raise ValueError("阈值无效")
        return self


def change(sql, key, rule, at, revision=None):
    if rule.expires and rule.expires <= at:
        raise ValueError("到期时间已过")
    body = rule.model_dump_json()
    if revision is None:
        old = sql("SELECT body,removed FROM price_rule WHERE id=?", (key,)).first()
        if old:
            if old.body != body or old.removed:
                raise ValueError("请求编号重复")
            return
        if sql("SELECT count(*) FROM price_rule WHERE removed IS NULL").scalar() >= 50:
            raise ValueError("最多 50 条")
        sql(
            "INSERT INTO price_rule(id,created,body,enabled) VALUES(?,?,?,?)",
            (key, at, body, rule.enabled),
        )
    else:
        result = sql(
            """UPDATE price_rule SET body=?,enabled=?,revision=revision+1,previous=NULL,sample=?,last_fire=NULL
              WHERE id=? AND revision=? AND removed IS NULL""",
            (body, rule.enabled, at, key, revision),
        )
        if not result.rowcount:
            raise ValueError("版本已变化")


def percent(sql, source, t, value, window):
    left = t - window * 1000
    row = sql(
        "SELECT at,value FROM price_point WHERE source=? AND at>=? AND at<? ORDER BY at LIMIT 1",
        (source, left, t),
    ).first()
    if not row or row.at - left > min(window * 200, 10000 if source == "price" else 60000):
        return None
    return (value / D(row.value) - 1) * 100


def prices(sql, at, points):
    sql(
        """UPDATE price_rule SET enabled=0,revision=revision+1 WHERE enabled AND
        json_extract(body,'$.expires')<=?""",
        (at,),
    )
    fresh = {}
    for source, (t, x) in points.items():
        if not 0 <= at - t <= (10000 if source == "price" else 110000):
            continue
        value = number(x)
        prev = sql("SELECT max(at) FROM price_point WHERE source=?", (source,)).scalar()
        if prev and t <= prev:
            continue
        if prev and t - prev > (12000 if source == "price" else 120000):
            sql("DELETE FROM price_point WHERE source=?", (source,))
            sql(
                "UPDATE price_rule SET previous=NULL WHERE json_extract(body,'$.source')=? AND json_extract(body,'$.mode') IN ('up','down','rise','fall')",
                (source,),
            )
        sql("INSERT INTO price_point VALUES(?,?,?)", (source, t, str(value)))
        fresh[source] = (t, value)
    for r in sql("SELECT * FROM price_rule WHERE enabled AND removed IS NULL").mappings().all():
        p = Rule.model_validate_json(r.body)
        if p.source not in fresh:
            continue
        t, value = fresh[p.source]
        if t < r.created or (r.sample and t <= r.sample):
            continue
        threshold = D(p.target)
        previous = D(r.previous) if r.previous is not None else None
        if p.mode in ("rise", "fall"):
            delta = percent(sql, p.source, t, value, p.window)
            if delta is None:
                continue
            observed = delta if p.mode == "rise" else -delta
            hit = observed >= threshold and (previous is None or previous < threshold)
        else:
            observed = value
            if p.mode == "above":
                hit = value > threshold and (previous is None or previous <= threshold)
            elif p.mode == "below":
                hit = value < threshold and (previous is None or previous >= threshold)
            elif p.mode == "up":
                hit = previous is not None and previous < threshold <= value
            else:
                hit = previous is not None and previous > threshold >= value
        fire = hit and (not r.last_fire or t - r.last_fire >= p.cooldown * 1000)
        if fire:
            sql(
                "INSERT INTO price_hit(rule,at,value,body) VALUES(?,?,?,?)",
                (r.id, t, str(value), dump(dict(rule=json.loads(r.body), observed=str(observed)))),
            )
            enqueue(
                sql,
                f"price:{r.id}:{t}",
                "price",
                "price:" + r.id,
                p.name + " · " + str(value) + " USDT",
                1,
                at,
                target=r.id,
            )
        sql(
            """UPDATE price_rule SET previous=?,sample=?,last_fire=?,enabled=?,revision=revision+? WHERE id=?""",
            (
                str(observed),
                t,
                t if fire else r.last_fire,
                int(not fire or p.repeat),
                int(fire and not p.repeat),
                r.id,
            ),
        )


def incident(sql, at, quality, code, active, level, threshold, value, category="risk", ticket=None):
    if active is None:
        return
    row = sql(
        "SELECT id FROM monitor_risk WHERE code=? AND ticket IS ? AND recovered IS NULL",
        (code, ticket),
    ).first()
    if active and not row:
        details = dict(
            source="BingX" if category == "risk" else "monitor",
            reason=code,
            quality=quality,
            threshold=threshold,
            value=value,
        )
        key = sql(
            "INSERT INTO monitor_risk(code,level,at,ticket,body) VALUES(?,?,?,?,?)",
            (code, level, at, ticket, dump(details)),
        ).lastrowid
        enqueue(
            sql,
            "risk:" + str(key),
            category,
            code + (ticket or ""),
            code,
            level,
            at,
            target=str(key),
        )
    elif not active and row:
        sql("UPDATE monitor_risk SET recovered=? WHERE id=?", (at, row.id))
        enqueue(
            sql,
            "restore:" + str(row.id),
            category,
            "restore:" + code,
            code + " · 已恢复",
            0,
            at,
            target=str(row.id),
        )


def market_items(c):
    return {
        k: c.item(k) for k in ("price", "premiumIndex", "depth", "ticker", "trades", "openInterest")
    }


def assess(sql, at, c, s, health, failures, items):
    q = health["state"]

    def system(name, active, value, level=3):
        incident(sql, at, q, name, active, level, "出现异常", value, "system")

    errors = health.get("errors", {})
    stats = health.get("stats", {})
    last = get(sql, "counts", {})
    for key, label in [
        ("invalid", "行情数据异常"),
        ("storage_errors", "数据库异常"),
        ("limits", "API 请求受限"),
        ("rest_errors", "REST 请求失败"),
    ]:
        count = stats.get(key, 0)
        system(
            label,
            count > last.get(key, 0)
            or (key == "limits" and q == "limited")
            or (key == "rest_errors" and bool(errors))
            or (key == "storage_errors" and failures.get("database", 0) > 0),
            count,
        )
    put(sql, "counts", stats)
    system("行情连接中断", health.get("connection") != "connected", q, 4)
    system(
        "WebSocket 重连失败",
        q == "reconnecting" and stats.get("disconnects", 0) >= 2,
        stats.get("disconnects", 0),
    )
    system("K 线缺失", q == "gap" or bool(health.get("pending")), health.get("pending", []))
    system("历史补偿异常", any(k in errors for k in STEPS), list(errors))
    for key, label in [
        ("strategy", "策略引擎异常"),
        ("risk", "风控核验异常"),
        ("task", "监控任务异常"),
        ("notify", "通知服务异常"),
    ]:
        system(label, bool(failures.get(key)), failures.get(key, 0), 4)
    stale = [
        k
        for k, v in items.items()
        if k != "openInterest"
        and (v["state"] in ("stale", "unavailable") or v.get("time", at) > at)
    ]
    system("行情过期或不可用", bool(stale) or q == "stale", stale, 4)
    system("行情延迟", q == "delayed" or any(v["state"] == "delayed" for v in items.values()), q)

    def live(k):
        x = items[k]
        return (
            x.get("data")
            if x["state"] == "live" and not x.get("reason") and x.get("time", at + 1) <= at
            else None
        )

    def risk(name, value, threshold, level=3):
        incident(
            sql, at, q, name, None if value is None else value >= threshold, level, threshold, value
        )

    points = {}
    price = live("price")
    if price:
        points["price"] = (items["price"]["time"], price["price"])
    premium = live("premiumIndex")
    if premium:
        for k in ("markPrice", "indexPrice"):
            points[k] = (items["premiumIndex"]["time"], premium[k])
        risk("资金费率异常", abs(D(str(premium["lastFundingRate"]))), D("0.001"))
    prices(sql, at, points)
    if price:
        delta = percent(sql, "price", points["price"][0], number(price["price"]), 60)
        if delta is not None:
            risk("一分钟急涨", delta, 1)
            risk("一分钟急跌", -delta, 1)
    book = live("depth")
    if book:
        b, a = [sum((number(x[1]) for x in book[side]), D(0)) for side in ("bids", "asks")]
        risk("盘口失衡", abs(b - a) / (a + b), D("0.8"), 2)
    oi = live("openInterest")
    # Current collector explicitly suppresses unverified units.
    if oi and items["openInterest"].get("unit_confirmed") and oi.get("unit"):
        prior = get(sql, "oi")
        current = number(oi["openInterest"])
        if prior and prior["unit"] == oi["unit"] and prior["at"] < items["openInterest"]["time"]:
            risk("持仓量异常变化", abs(current / D(prior["x"]) - 1), D("0.1"))
        put(sql, "oi", dict(at=items["openInterest"]["time"], unit=oi["unit"], x=str(current)))
    data = s.analysis
    if (
        health["valid"]
        and data.get("analysis_validity")
        and 0 <= at - data["as_of"] < 60000
        and not data.get("preview")
    ):
        f = data["frames"]
        rank = max(
            (
                v["volatility"]["rank"]
                for v in f.values()
                if v.get("volatility", {}).get("rank") is not None
            ),
            default=None,
        )
        risk("波动率升高", rank, s.p.extreme)
        risk("成交量异常", f["1m"]["indicators"].get("rvol"), 3, 2)
        for r in records(sql, at, active=True):
            t = r["snapshot"]
            if rank is not None and r["state"] != "已过期":
                incident(
                    sql,
                    at,
                    q,
                    "策略风险升高",
                    rank >= 0.90 or bool(data["critical_conflict"]),
                    3,
                    "波动分位 ≥ 90% 或关键方向冲突",
                    dict(rank=rank, conflict=data["critical_conflict"]),
                    ticket=t["id"],
                )
        risk("多周期趋势冲突", int(data["critical_conflict"]), 1)
        trend = [f[k]["trend"].get("direction") for k in ("1h", "4h")]
        if None not in trend:
            prior = get(sql, "trend", trend)
            risk("趋势结构变化", int(prior != trend), 1, 2)
            if prior != trend:
                put(sql, "trend", trend)
    put(
        sql,
        "market",
        dict(
            at=at,
            quality=q,
            latency=at - items["price"]["time"] if price else None,
            closed=c.latest.copy(),
            forming={i: x.get("time") for i, x in c.forming.copy().items()},
            states={k: v["state"] for k, v in items.items()},
            interest_unit=bool(items["openInterest"].get("unit_confirmed")),
            values={k: live(k) for k in ("price", "premiumIndex", "ticker", "trades", "depth")},
        ),
    )
    return stale
