"""Private routes for one Android owner. Never accept a plan or exchange credentials."""

import hmac
import os
import re
import threading
from collections import deque
from dataclasses import asdict
from hashlib import sha256
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import ValidationError

from ..archive import now
from .config import NAMES, RISK_VERSION, VERSION, Profile
from .engine import choose
from .lifecycle import TERMINAL
from .repository import dump, records

requests: deque = deque()
guard = threading.Lock()


def access(request: Request):
    with guard:
        at = monotonic()
        while requests and at - requests[0] >= 60:
            requests.popleft()
        if len(requests) >= 120:
            raise HTTPException(429, "请求受限")
        requests.append(at)
    s = getattr(request.app.state, "strategies", None)
    if not s:
        raise HTTPException(503, "策略服务未启动")
    return s


def private(request: Request, s=Depends(access)):
    expected = os.getenv("BTC_PRIVATE_OWNER_SHA256", "")
    header = request.headers.get("authorization", "")
    if not (
        re.fullmatch("[a-f0-9]{64}", expected)
        and re.fullmatch("Bearer [a-f0-9]{64}", header)
        and hmac.compare_digest(expected, sha256(header[7:].encode()).hexdigest())
    ):
        raise HTTPException(403, "未配置专用私有服务或设备凭据无效")
    return s


router = APIRouter(prefix="/api/v1/strategies")


def reply(s, **values):
    return Response(
        dump(
            dict(
                version=VERSION,
                risk_version=RISK_VERSION,
                time=now(),
                config_version=s.p.version,
                **values,
            )
        ),
        media_type="application/json",
    )


@router.get("/config")
def config(s=Depends(access)):
    return reply(s, strategies=NAMES, rules=asdict(s.p), contract=s.contract, execution=False)


@router.get("/health")
def health(s=Depends(access)):
    return reply(
        s, observed=s.observed, running=s.thread.is_alive(), contract_checked=bool(s.contract)
    )


@router.post("/{action}")
async def settings(
    request: Request, action: Literal["preflight", "profile", "sizing", "clear"], s=Depends(private)
):
    if action == "clear":
        s.configure(None)
        return reply(s, configured=False)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4096:
            raise HTTPException(413, "参数过长")
        raw.extend(chunk)
    try:
        p = Profile.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "请检查风险字段、类型、精度与比例") from None
    if action == "profile":
        s.configure(p)
    if action == "sizing":
        with s.lock:
            if not s.summary()["ready"]:
                raise HTTPException(409, "等待行情复核")
            at = now()
            ticket, why = choose(
                s.analysis, s.signals, s.c.item("price"), s.contract, at, p, s.p, s.funding(at)
            )
            return reply(s, estimate=ticket["risk"] if ticket else None, reasons=why, preview=True)
    return reply(s, budget=p.budget, configured=action == "profile")


@router.get("/current")
def current(s=Depends(private)):
    with s.lock, s.db.connect() as conn:
        rows = records(conn.exec_driver_sql, now(), active=True)
        state = s.summary()
        return reply(
            s,
            **state,
            active=[r for r in rows if r["state"] not in TERMINAL] if state["ready"] else [],
        )


@router.get("/history")
def history(
    before: int = Query(2**53 - 1, gt=0, lt=2**53),
    limit: int = Query(10, ge=1, le=30),
    s=Depends(private),
):
    with s.db.connect() as conn:
        rows = records(conn.exec_driver_sql, now(), before, limit)
        return reply(
            s, rows=rows, cursor=rows[-1]["snapshot"]["signal"] if len(rows) == limit else None
        )


@router.get("/history/{key}")
def detail(key: str, s=Depends(private)):
    with s.db.connect() as conn:
        sql = conn.exec_driver_sql
        rows = records(sql, now(), key=key) if re.fullmatch("[a-f0-9]{64}", key) else []
        if not rows:
            raise HTTPException(404, "策略不存在")
        events = sql(
            "SELECT seq,at,state,note FROM strategy_event WHERE ticket=? ORDER BY seq DESC LIMIT 100",
            (key,),
        ).mappings()
        return reply(s, record=rows[0], events=[dict(x) for x in events])
