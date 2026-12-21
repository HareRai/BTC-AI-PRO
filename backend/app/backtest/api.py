"""Private local research endpoints. No host, filename or SQL in request bodies."""

import gzip
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field

from ..archive import now
from ..market import STEPS
from ..strategy.api import private
from ..strategy.config import NAMES
from ..strategy.repository import dump
from .config import VERSION, Study
from .jobs import DONE, STATES, db, enqueue, fetch, finish, source
from .report import csv_rows, incident_csv, readable


class Limited(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def bounded(req: Request):
            if req.method == "POST":
                data = bytearray()
                async for chunk in req.stream():
                    data.extend(chunk)
                    if len(data) > 16384:
                        raise HTTPException(413, "请求过大")
                req._body = bytes(data)
            try:
                return await handler(req)
            except LookupError as e:
                raise HTTPException(404, "任务不存在") from e
            except (ValueError, OverflowError) as e:
                raise HTTPException(409, str(e)[:160]) from e
            except (sqlite3.Error, OSError) as e:
                raise HTTPException(503, "历史存储暂不可用") from e

        return bounded


router = APIRouter(prefix="/api/v1/backtests", dependencies=[Depends(private)], route_class=Limited)


def reply(**fields):
    return Response(
        dump(dict(version=VERSION, time=now(), **fields)), media_type="application/json"
    )


@router.get("/capabilities")
def capabilities():
    try:
        path, version, sha = source()
        with gzip.open(path, "rt") as fp:
            header = json.loads(fp.readline(4096))
        info = dict(
            configured=True,
            end=header["end"],
            requested_days=header["days"],
            data_version=version,
            commit=sha,
        )
    except (OSError, ValueError, EOFError, KeyError, TypeError):
        info = dict(configured=False)
    return reply(
        **info, strategies=NAMES, periods=list(STEPS), execution=False, queue=4, states=STATES
    )


@router.post("")
def submit(c: Study):
    if c.end > now():
        raise HTTPException(422, "结束日期在未来")
    return reply(id=enqueue(c))


@router.get("")
def recent(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=1000000)):
    with db() as conn:
        items = conn.execute(
            "SELECT id,state,created,started,finished,error,checksum FROM backtest_run ORDER BY created DESC,id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        return reply(items=[dict(x) for x in items])


def completed(key):
    info = fetch(key)
    if info["state"] != DONE:
        raise HTTPException(409, "任务未完整结束")
    return info


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=2, max_length=12)
    sort: Literal[
        "total_return",
        "max_drawdown",
        "sharpe",
        "profit_factor",
        "avg_r",
        "trades",
        "holdout",
        "robustness",
    ] = "max_drawdown"


@router.post("/compare")
def compare(c: Comparison):
    result = []
    signature = None
    for key in dict.fromkeys(c.ids):
        info = completed(key)
        cfg = info["config"]
        common = {k: v for k, v in cfg.items() if k not in ("cadence", "profile")}
        profile = {k: v for k, v in cfg["profile"].items() if k != "enabled"}
        sig = dump([info["data_version"], info["commit_sha"], common, profile])
        if signature and signature != sig:
            raise HTTPException(409, "数据、研究区间、成本或资金配置不可比")
        signature = sig
        report = info["report"]
        val = report["validation"]
        m = report["metrics"]
        values = dict(
            **m, holdout=val.get("holdout", {}).get("return_rate"), robustness=val.get("walk_mean")
        )
        result.append(
            dict(
                id=key,
                metrics=values,
                score=values[c.sort],
                cadence=cfg["cadence"],
                enabled=cfg["profile"]["enabled"],
            )
        )
    if len(result) < 2:
        raise HTTPException(422, "请选择不同任务")
    direction = 1 if c.sort == "max_drawdown" else -1
    result.sort(key=lambda x: (x["score"] is None, direction * (x["score"] or 0)))
    return reply(items=result)


@router.get("/{key}")
@router.get("/{key}/progress")
def status(key: str):
    info = fetch(key)
    info.pop("report")
    return reply(run=info)


@router.post("/{key}/cancel")
def cancel(key: str):
    if not finish(key, "已取消"):
        raise HTTPException(409, "任务不存在或已经结束")
    return reply(id=key)


@router.post("/{key}/rerun")
def rerun(key: str):
    info = fetch(key)
    if info["finished"] is None:
        raise HTTPException(409, "请先终止原任务")
    return reply(id=enqueue(Study.model_validate(info["config"])))


@router.post("/{key}/delete")
def remove(key: str, confirm: str):
    if key != confirm:
        raise HTTPException(409, "删除前需确认任务编号")
    with db() as conn:
        if not conn.execute(
            "DELETE FROM backtest_run WHERE id=? AND finished IS NOT NULL", (key,)
        ).rowcount:
            raise HTTPException(409, "仅可清理已终止任务")
    return reply(deleted=key)


def page(key, kind, offset, limit, desc=False, name=None, side=None):
    where = "run_id=? AND kind=?"
    args = [key, kind]
    if name:
        if name not in NAMES:
            raise HTTPException(422, "策略名称无效")
        where += " AND name=?"
        args.append(name)
    if side:
        where += " AND side=?"
        args.append(side)
    with db() as conn:
        sort = "DESC" if desc else "ASC"
        rows = conn.execute(
            f"SELECT body FROM backtest_row WHERE {where} ORDER BY seq {sort} LIMIT ? OFFSET ?",
            (*args, limit, offset),
        )
        return [json.loads(row[0]) for row in rows]


@router.get("/{key}/export")
def export(key: str, format: Literal["json", "csv", "md", "incidents"] = "json"):
    info = completed(key)
    report = dict(
        **info["report"],
        id=key,
        checksum=info["checksum"],
        created=info["created"],
        started=info["started"],
        finished=info["finished"],
    )
    suffix = str(format)
    if format == "csv":
        content = csv_rows(page(key, "trades", 0, -1))
        mime = "text/csv"
    elif format == "incidents":
        if "incidents" not in report:
            raise HTTPException(409, "历史报告不包含执行事件清单")
        content = incident_csv(report["incidents"])
        suffix = "incidents.csv"
        mime = "text/csv"
    elif format == "md":
        content = readable(report)
        mime = "text/markdown"
    else:
        content = dump(report)
        mime = "application/json"
    return Response(
        content,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="research-{key}.{suffix}"'},
    )


@router.get("/{key}/{section}")
def section(
    key: str,
    section: Literal[
        "report",
        "trades",
        "events",
        "orders",
        "equity",
        "drawdown",
        "metrics",
        "costs",
        "validation",
    ],
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=2000000),
    desc: bool = False,
    name: str | None = None,
    side: Literal["1", "-1"] | None = None,
):
    info = completed(key)
    value = info["report"]
    if section in ("trades", "events", "orders", "equity", "drawdown"):
        k = "equity" if section == "drawdown" else section
        value = page(key, k, offset, limit, desc, name, side)
    elif section != "report":
        value = value[section]
    return reply(id=key, checksum=info["checksum"], data=value)
