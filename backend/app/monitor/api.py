"""Private single-owner operations. Never expose an arbitrary delivery destination."""

import asyncio
import json
import resource
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.routing import APIRoute
from pydantic import Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from ..archive import now
from ..strategy.api import private
from ..strategy.lifecycle import PAUSE, TERMINAL
from ..strategy.repository import dump
from .alerts import Rule, change
from .delivery import enqueue
from .journal import archive
from .store import Category, Model, Preferences, Schedule, get, preferences, put, transaction


class Timed(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                async with asyncio.timeout(8):
                    return await handler(request)
            except (TimeoutError, SQLAlchemyError):
                raise HTTPException(503, "服务超时或存储异常") from None
            except LookupError:
                raise HTTPException(404, "记录不存在") from None
            except (ValueError, ValidationError, RecursionError):
                raise HTTPException(422, "请核对参数、版本和数量限制") from None

        return handle


router = APIRouter(prefix="/api/v1/monitor", route_class=Timed)
Id = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]


class New(Model):
    id: Id
    rule: Rule


class Edit(New):
    revision: int = Field(gt=0, lt=2**31)


class Key(Model):
    id: Id


class Toggle(Key):
    revision: int = Field(gt=0, lt=2**31)
    enabled: bool


class Ticket(Model):
    id: str = Field(pattern="^[0-9a-f]{64}$")


class Message(Model):
    id: int = Field(gt=0, lt=2**53)


class Empty(Model):
    pass


COMMANDS: dict[str, type[Model]] = {
    "start": Empty,
    "resume": Empty,
    "pause": Empty,
    "config": Schedule,
    "preferences": Preferences,
    "archive": Ticket,
    "create": New,
    "edit": Edit,
    "toggle": Toggle,
    "remove": Key,
    "read": Message,
    "read-all": Empty,
    "test": Key,
}


def reply(s, **body):
    stamp = now()
    return Response(
        dump(
            dict(
                version="0.6.0",
                time=stamp,
                source="BingX BTC-USDT / private",
                observed=s.last_watch,
                freshness=s.c.status()["state"]
                if s.options.running and 0 <= stamp - s.last_watch <= 10000
                else "unavailable",
                **body,
            )
        ),
        media_type="application/json",
    )


async def payload(request: Request, s=Depends(private)):
    model = COMMANDS.get(request.path_params["action"])
    if not model:
        raise HTTPException(404, "操作不存在")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4096:
            raise HTTPException(413, "参数过长")
        raw.extend(chunk)
    return model.model_validate_json(raw)


@router.post("/{action}")
def mutation(action: str, data=Depends(payload), s=Depends(private)):
    at = now()
    if action in ("start", "resume", "pause", "config"):
        with s.lock:
            s.update(
                s.options.model_copy(update=data.model_dump(exclude_unset=True))
                if action == "config"
                else s.options.model_copy(update={"running": action != "pause"})
            )
        return reply(s, config=s.options.model_dump())
    with transaction(s.db) as sql:
        if action == "preferences":
            data = preferences(sql).model_copy(update=data.model_dump(exclude_unset=True))
            put(sql, "preferences", data.model_dump())
            for category in ("signal", "strategy", "price", "risk", "system"):
                if not data.enabled or not getattr(data, category):
                    sql(
                        "UPDATE delivery SET state='cancelled' WHERE category=? AND state IN ('pending','sending')",
                        (category,),
                    )
        elif action == "archive":
            archive(sql, data.id, at)
        elif action in ("create", "edit"):
            change(sql, data.id, data.rule, at, getattr(data, "revision", None))
        elif action == "toggle":
            raw = sql(
                "SELECT body FROM price_rule WHERE id=? AND removed IS NULL", (data.id,)
            ).scalar()
            if not raw:
                raise LookupError
            rule = Rule.model_validate_json(raw).model_copy(update=dict(enabled=data.enabled))
            change(sql, data.id, rule, at, data.revision)
        elif action == "remove":
            sql(
                "UPDATE price_rule SET enabled=0,removed=? WHERE id=? AND removed IS NULL",
                (at, data.id),
            )
        elif action == "test":
            enqueue(
                sql,
                "test:" + data.id,
                "system",
                "test",
                "站内测试消息 · 未验证远程推送",
                0,
                at,
                expires=at + 60000,
            )
        else:
            where = " AND id=?" if action == "read" else ""
            sql(
                "UPDATE delivery SET seen=? WHERE state='server_sent' AND seen IS NULL" + where,
                (at, data.id) if where else (at,),
            )
    return reply(s, ok=True)


def stats(sql):
    runs = (
        sql("""SELECT count(*) runs,avg(duration) average_ms,max(duration) max_ms,max(at) last_run,
        count(*) FILTER(WHERE outcome='success') success,count(*) FILTER(WHERE outcome='failed') failed,
        count(*) FILTER(WHERE outcome='skipped') skipped FROM monitor_run""")
        .mappings()
        .one()
    )
    counts = {
        table: sql("SELECT count(*) FROM " + table).scalar()
        for table in ("monitor_signal", "strategy_ticket", "monitor_risk")
    }
    queue = dict(sql("SELECT state,count(*) FROM delivery GROUP BY state").all())
    return dict(
        **runs,
        **counts,
        queue=queue,
        retries=sql("SELECT coalesce(sum(max(0,tries-1)),0) FROM delivery").scalar(),
        attempts=sql("SELECT count(*) FROM delivery_attempt WHERE state='sending'").scalar(),
        cpu_seconds=time.process_time(),
        rss_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


@router.get("/status")
def status(s=Depends(private)):
    with transaction(s.db, False) as sql:
        last = (
            sql("SELECT id,code,at,level,recovered FROM monitor_risk ORDER BY id DESC LIMIT 1")
            .mappings()
            .first()
        )
        alert = sql("SELECT max(level) FROM monitor_risk WHERE recovered IS NULL").scalar()
        unread = sql(
            "SELECT count(*) FROM delivery WHERE state='server_sent' AND seen IS NULL"
        ).scalar()
        recent = [
            dict(r)
            for r in sql(
                """SELECT id,title,level,category,target,sent,expires,score FROM delivery
            WHERE state='server_sent' AND sent>? AND expires>? AND seen IS NULL ORDER BY sent DESC,id DESC LIMIT 32""",
                (now() - 30000, now()),
            ).mappings()
        ]
        signal = (
            sql("""SELECT id,kind,at,json_extract(body,'$.name') AS name
            FROM monitor_signal ORDER BY seq DESC LIMIT 1""")
            .mappings()
            .first()
        )
        return reply(
            s,
            config=s.options.model_dump(),
            preferences=preferences(sql).model_dump(),
            unread=unread,
            signal=dict(signal) if signal else None,
            alert=dict(last) if last else None,
            risk=alert,
            recent=recent,
            next=s.due if s.options.running else None,
            last_analysis=s.last_assessment,
            tasks=dict(strategy=s.thread.is_alive(), monitor=s.worker.is_alive()),
            failures=dict(s.failures),
            remote="unconfigured",
            pending=sql(
                "SELECT count(*) FROM delivery WHERE state in ('pending','sending')"
            ).scalar(),
        )


@router.get("/metrics")
def metrics(s=Depends(private)):
    with transaction(s.db, False) as sql:
        return reply(
            s,
            metrics=stats(sql),
            strategy=dict(s.stats),
            market=get(sql, "market"),
            collector=s.c.status(),
        )


TABLES = {
    "messages": "delivery",
    "signals": "monitor_signal",
    "risks": "monitor_risk",
    "rules": "price_rule",
    "hits": "price_hit",
    "runs": "monitor_run",
    "attempts": "delivery_attempt",
    "queue": "delivery",
}


@router.get("/{kind}")
def browse(
    kind: Literal["messages", "signals", "risks", "rules", "hits", "runs", "attempts", "queue"],
    limit: int = Query(20, ge=1, le=50),
    before: int = Query(2**53 - 1, gt=0, lt=2**53),
    id: int | None = Query(None, gt=0, lt=2**53),
    category: Category | None = None,
    rule: str | None = Query(None, pattern="^[a-f0-9]{32}$"),
    active: bool = False,
    ticket: str | None = Query(None, pattern="^[a-f0-9]{64}$"),
    s=Depends(private),
):
    key = "seq" if kind == "signals" else "rowid" if kind == "rules" else "id"
    filters = [key + "<?"]
    params: list = [before]
    if id:
        filters.append(key + "=?")
        params.append(id)
    if kind == "messages":
        filters.append("state='server_sent'")
        if category:
            filters.append("category=?")
            params.append(category)
    if kind == "hits" and rule:
        filters.append("rule=?")
        params.append(rule)
    if kind == "signals" and ticket:
        filters.append("ticket=?")
        params.append(ticket)
    if kind == "rules":
        filters.append("removed IS NULL")
    if kind == "risks" and active:
        filters.append("recovered IS NULL")
    with transaction(s.db, False) as sql:
        rows = sql(
            f"SELECT {key} AS cursor,* FROM {TABLES[kind]} WHERE {' AND '.join(filters)} ORDER BY {key} DESC LIMIT ?",
            (*params, limit),
        ).mappings()
        items = [dict(r) for r in rows]
        for item in items:
            if "body" in item:
                item["body"] = json.loads(item["body"])
            if kind == "rules":
                item["body"]["enabled"] = bool(item["enabled"])
            if kind == "messages":
                item["attempts"] = [
                    dict(x)
                    for x in sql(
                        "SELECT at,state,reason FROM delivery_attempt WHERE message=? ORDER BY id",
                        (item["id"],),
                    ).mappings()
                ]
        return reply(s, items=items, cursor=items[-1]["cursor"] if len(items) == limit else None)


@router.get("/tickets/list")
def tickets(
    side: Literal["1", "-1"] | None = None,
    state: str | None = Query(None, min_length=1, max_length=30),
    grade: Literal["高风险", "较高风险", "正常观察风险"] | None = None,
    active: bool = False,
    since: int = Query(0, ge=0, lt=2**53),
    before: int = Query(2**53 - 1, gt=0, lt=2**53),
    limit: int = Query(10, ge=1, le=30),
    s=Depends(private),
):
    with s.lock, transaction(s.db, False) as sql:
        stamp = now()
        if active and (not s.options.running or not s.profile or not s.summary()["ready"]):
            return reply(s, rows=[], cursor=None)
        where = ["t.signal>=?", "t.signal<?"]
        args: list = [since, before]
        for attr, v in (("side", side), ("grade", grade)):
            if v:
                where.append(f"json_extract(t.body,'$.{attr}')=?")
                args.append(int(v) if attr == "side" else v)
        if state:
            where.append(
                "CASE WHEN t.expires<=? AND e.state NOT IN ("
                + ",".join("?" * len(TERMINAL))
                + ") THEN '已过期' ELSE e.state END=?"
            )
            args.extend([stamp, *TERMINAL, state])
        if active:
            where.append(
                "e.state<>? AND t.expires>? AND e.state NOT IN ("
                + ",".join("?" * len(TERMINAL))
                + ")"
            )
            args.extend([PAUSE, stamp, *TERMINAL])
        rows = sql(
            """SELECT t.body,e.state,e.at,e.note FROM strategy_ticket t JOIN strategy_event e
            ON e.seq=(SELECT max(seq) FROM strategy_event WHERE ticket=t.id) WHERE """
            + " AND ".join(where)
            + " ORDER BY t.signal DESC LIMIT ?",
            (*args, limit),
        )
        data = [
            dict(snapshot=json.loads(body), state=label, updated=t, note=note)
            for body, label, t, note in rows
        ]
        for r in data:
            if r["snapshot"]["expires"] <= stamp and r["state"] not in TERMINAL:
                r["state"] = "已过期"
        return reply(
            s, rows=data, cursor=data[-1]["snapshot"]["signal"] if len(data) == limit else None
        )
