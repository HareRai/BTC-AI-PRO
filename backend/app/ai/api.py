"""Private explanation endpoints. No provider can write strategy or risk state."""

import asyncio
import json
import re
import threading
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from ..archive import now
from ..monitor.store import transaction
from ..strategy.api import private
from ..strategy.repository import dump
from .cost import M, Policy, denial, meter, periods
from .provider import PROMPT_VERSION, OpenAIProvider, ProviderError
from .report import (
    SCHEMA,
    TEMPLATE_VERSION,
    TTL,
    guard_state,
    hashes,
    make_report,
    read_report,
    snapshot,
)

HEX = r"^[0-9a-f]{64}$"
Ident = Annotated[str, Path(pattern=HEX)]
HISTORY = 30 * 86_400_000
MAX_RUNNING = 2


class Guarded(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            if request.method == "POST":
                data = bytearray()
                async for part in request.stream():
                    if len(data) + len(part) > 4096:
                        raise HTTPException(413, "请求过大")
                    data.extend(part)
                request._body = bytes(data)
            try:
                return await handler(request)
            except LookupError:
                raise HTTPException(404, "分析证据或任务不存在") from None
            except SQLAlchemyError:
                raise HTTPException(503, "分析报告存储暂不可用") from None
            except (ValidationError, ValueError, TypeError, KeyError, OverflowError):
                raise HTTPException(409, "分析证据不可用，请刷新") from None

        return handle


router = APIRouter(prefix="/api/v1/ai", route_class=Guarded)


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    snapshot_id: str = Field(pattern=HEX)
    request_id: str | None = Field(default=None, pattern=HEX)


def reply(**data):
    return dict(version="0.7.0", time=now(), **data)


def amount(micros):
    whole, rest = divmod(micros, M)
    return f"{whole}.{rest:06d}"


def public(row):
    return dict(
        id=row["id"],
        state="cancelled" if row["cancel"] else row["state"],
        report_id=row["report"],
        reason=row["reason"],
    )


def job(sql, key):
    found = sql("SELECT * FROM ai_job WHERE id=?", (key,)).mappings().first()
    if not found:
        raise LookupError
    return found


def request_key(request, ident):
    # private() has already verified the bearer; never store its value or the client's raw ID.
    return hashes(["ai-request-1", request.headers["authorization"], ident])


def request_job(sql, key):
    return (
        sql(
            "SELECT j.* FROM ai_request r JOIN ai_job j ON j.id=r.job WHERE r.id=?",
            (key,),
        )
        .mappings()
        .first()
    )


def saved_snapshot(sql, key):
    found = sql("SELECT body FROM ai_snapshot WHERE id=?", (key,)).scalar()
    if not found:
        raise LookupError
    value = json.loads(found)
    stable = dict(value)
    if stable.pop("snapshot_id", None) != key or hashes(stable) != key:
        raise ValueError("snapshot integrity")
    return value


def put_report(sql, report):
    sql(
        """INSERT INTO ai_report(id,snapshot,at,kind,body) VALUES(?,?,?,?,?)
        ON CONFLICT(id) DO NOTHING""",
        (
            report.report_id,
            report.snapshot_id,
            report.generated_at,
            report.provider,
            report.model_dump_json(),
        ),
    )


def cleanup(sql, at):
    _, month_start = periods(at)
    cutoff = min(at - HISTORY, month_start)
    sql(
        "DELETE FROM ai_job WHERE id IN (SELECT id FROM ai_job WHERE at<? AND state<>'running' LIMIT 100)",
        (cutoff,),
    )
    sql(
        """DELETE FROM ai_report WHERE seq IN (SELECT seq FROM ai_report
        WHERE at<? AND NOT EXISTS(SELECT 1 FROM ai_job WHERE report=ai_report.id) LIMIT 100)""",
        (cutoff,),
    )
    sql(
        """DELETE FROM ai_snapshot WHERE id IN (SELECT id FROM ai_snapshot WHERE at<?
        AND NOT EXISTS(SELECT 1 FROM ai_report WHERE snapshot=ai_snapshot.id)
        AND NOT EXISTS(SELECT 1 FROM ai_job WHERE snapshot=ai_snapshot.id) LIMIT 100)""",
        (cutoff,),
    )


def recovery(engine):
    # OpenAI jobs with a process interruption cannot safely be replayed.
    with transaction(engine) as sql:
        sql("""UPDATE ai_job SET state=CASE WHEN cancel=1 THEN 'cancelled' ELSE 'failed' END,
              reason='interrupted', charged=CASE WHEN sent=1 THEN reserve ELSE 0 END,
              unknown=CASE WHEN sent=1 THEN reserve ELSE 0 END WHERE state='running'""")


def create_state(app, db):
    recovery(db)
    app.state.ai_tasks = set()
    app.state.ai_local_lock = threading.Lock()
    app.state.ai_last = {}
    app.state.ai_hits = 0
    app.state.ai_sweep = 0


async def close_state(app):
    tasks = list(app.state.ai_tasks)
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


def provider(request, p):
    # This injection is for process-local tests, not an environment value or route.
    injected = getattr(request.app.state, "ai_provider", None)
    if injected is not None:
        return "mock", "mock", injected
    if p.reason() is not None:
        return "local", None, None
    return (
        "openai",
        p.model,
        OpenAIProvider(
            p.model,
            p.secret,
            p.timeout,
            p.max_output,
            authorized=True,
            max_input_tokens=p.max_input,
        ),
    )


@router.get("/status")
def status(request: Request, s=Depends(private)):
    p = Policy.load()
    mode, model, _ = provider(request, p)
    with transaction(s.db, False) as sql:
        at = now()
        real, mock = meter(sql, at, "openai"), meter(sql, at, "mock")
        reason = denial(sql, p, at, mode, getattr(request.app.state, "ai_mock_limit", 500))
    return reply(
        provider=mode,
        model=model,
        enabled=mode != "local" and reason is None,
        reason=reason,
        cache_ttl_seconds=TTL // 1000,
        usage=dict(
            requests=real["monthly"] + mock["monthly"],
            daily_remaining=amount(max(0, p.daily_budget - real["day_cost"])),
            monthly_remaining=amount(max(0, p.monthly_budget - real["month_cost"])),
            simulated=mock["sent"],
            real=real["sent"],
            input_tokens=real["input_tokens"],
            output_tokens=real["output_tokens"],
            estimated_usd=amount(real["month_cost"]),
            unknown_usd=amount(real["unknown"]),
            successful=real["success"],
            unsuccessful=real["failures"],
            duration_ms=real["duration_ms"],
            cache_hits=request.app.state.ai_hits,
        ),
    )


@router.get("/local")
def local(
    request: Request,
    backtest_id: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]{1,64}$"),
    s=Depends(private),
):
    state = request.app.state
    if not state.ai_local_lock.acquire(timeout=2):
        raise HTTPException(503, "本地报告生成繁忙")
    try:
        at = now()
        prior = state.ai_last.get(backtest_id)
        if (
            prior
            and 0 <= at - prior[0]["collected_at"] <= 1000
            and prior[0]["anchor"] == guard_state(s, at)
        ):
            state.ai_hits += 1
            return reply(report=prior[1])
        value = snapshot(s, backtest_id)
        report = make_report(value)
        with transaction(s.db) as sql:
            sql(
                """INSERT INTO ai_snapshot VALUES(?,?,?,?) ON CONFLICT(id) DO NOTHING""",
                (value["snapshot_id"], value["collected_at"], value["expires_at"], dump(value)),
            )
            put_report(sql, report)
            if at >= state.ai_sweep:
                cleanup(sql, at)
                state.ai_sweep = at + 60_000
        if len(state.ai_last) >= 16:
            state.ai_last.clear()
        state.ai_last[backtest_id] = (value, report)
        return reply(report=report)
    finally:
        state.ai_local_lock.release()


def reserve(s, key, mode, model, config, mock_limit, recover_key=None):
    at = now()
    current = guard_state(s, at)  # don't call the collector from a SQLite write transaction
    policy = hashes(
        [
            PROMPT_VERSION,
            SCHEMA,
            TEMPLATE_VERSION,
            config.provider,
            config.model,
            config.max_input,
            config.max_output,
            config.daily_budget,
            config.monthly_budget,
            config.daily_requests,
            config.monthly_requests,
            config.in_price,
            config.out_price,
            mock_limit,
        ]
    )
    with transaction(s.db) as sql:
        if recover_key:
            matched = request_job(sql, recover_key)
            if matched:
                if matched["snapshot"] != key:
                    raise HTTPException(409, "请求标识已用于其他分析快照")
                # Re-delivery returns the existing job and can never launch another model call.
                return public(matched), None, False
        v = saved_snapshot(sql, key)
        identity = hashes([key, mode, model, policy])
        existing = sql("SELECT * FROM ai_job WHERE id=?", (identity,)).mappings().first()
        if existing:
            if recover_key:
                sql("INSERT INTO ai_request(id,job) VALUES (?,?)", (recover_key, identity))
            return public(existing), v, False
        reason = (
            "snapshot_expired"
            if at >= v["expires_at"]
            or at < v["collected_at"]
            or current != v["anchor"]
            or not v.get("coherent")
            else denial(sql, config, at, mode, mock_limit)
        )
        if reason is None:
            # Never free a reservation until the bounded worker deadline plus margin.
            sql(
                """UPDATE ai_job SET state=CASE WHEN cancel=1 THEN 'cancelled' ELSE 'failed' END,
                reason='interrupted', charged=CASE WHEN sent=1 THEN reserve ELSE 0 END,
                unknown=CASE WHEN sent=1 THEN reserve ELSE 0 END
                WHERE state='running' AND at<?""",
                (at - 120_000,),
            )
            count = sql("SELECT count(*) FROM ai_job WHERE state='running'").scalar()
            if count >= MAX_RUNNING:
                reason = "busy"
        report = make_report(v, reason=reason, at=at) if reason else None
        if report:
            put_report(sql, report)
        sql(
            """INSERT INTO ai_job(id,snapshot,at,expires,state,provider,model,policy,report,reason,reserve)
             VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                identity,
                key,
                at,
                v["expires_at"],
                "complete" if reason else "running",
                mode if reason is None else "local",
                model,
                policy,
                report.report_id if report else None,
                reason,
                config.worst() if mode == "openai" and reason is None else 0,
            ),
        )
        if recover_key:
            sql("INSERT INTO ai_request(id,job) VALUES (?,?)", (recover_key, identity))
        return public(job(sql, identity)), v, not reason


def start_transport(s, identity, v):
    at = now()
    current = guard_state(s, at)
    with transaction(s.db) as sql:
        record = job(sql, identity)
        if record["state"] != "running" or record["cancel"]:
            return "cancelled"
        if at >= v["expires_at"] or current != v["anchor"]:
            return "snapshot_expired"
        sql("UPDATE ai_job SET sent=1 WHERE id=?", (identity,))
        return None


def finish(s, identity, v, mode, p, result, reason, possibly_billed, duration):
    at = now()
    if reason is None and (at >= v["expires_at"] or guard_state(s, at) != v["anchor"]):
        reason = "snapshot_expired"
    with transaction(s.db) as sql:
        row = job(sql, identity)
        if row["state"] != "running":
            return
        cancelled = bool(row["cancel"]) or reason == "cancelled"
        report = None
        if not cancelled:
            if reason is None:
                try:
                    report = make_report(
                        v, provider=mode, model=result.model, order=result.order, at=at
                    )
                except (ValueError, TypeError, AttributeError):
                    reason = "invalid_output"
            if report is None:
                report = make_report(v, reason=reason, at=at)
            put_report(sql, report)
        in_tok = result.input_tokens if result else 0
        out_tok = result.output_tokens if result else 0
        if mode == "openai":
            if result:
                charged, unknown = p.price(in_tok, out_tok), 0
            elif possibly_billed:
                charged = unknown = row["reserve"]
            else:
                charged = unknown = 0
        else:
            charged = unknown = 0
        sent_flag = row["sent"] if result or possibly_billed else 0
        sql(
            """UPDATE ai_job SET state=?,report=?,reason=?,charged=?,unknown=?,
          input_tokens=?,output_tokens=?,duration_ms=?,sent=? WHERE id=?""",
            (
                "cancelled" if cancelled else "complete",
                report.report_id if report else None,
                "cancelled" if cancelled else reason,
                charged,
                unknown,
                in_tok,
                out_tok,
                duration,
                sent_flag,
                identity,
            ),
        )


async def generate(s, identity, v, mode, config, adapter):
    started = perf_counter()
    answer = None
    reason = None
    billed = False
    sent = False
    try:
        reason = await asyncio.to_thread(start_transport, s, identity, v)
        if reason is None:
            eligible = [
                x.id for x in make_report(v).sections if x.id.startswith(("frame:", "strategy:"))
            ]
            sent = True
            async with asyncio.timeout(min(config.timeout or 6, 10)):
                result = await adapter.explain(v["snapshot_id"], eligible)
            if (
                type(result.input_tokens) is not int
                or type(result.output_tokens) is not int
                or not 0 <= result.input_tokens <= config.max_input
                or not 0 <= result.output_tokens <= config.max_output
                or result.simulated != (mode == "mock")
            ):
                raise ProviderError("token_limit", True)
            answer = result
    except ProviderError as exc:
        reason = exc.code if re.fullmatch(r"[a-z_]{1,60}", exc.code) else "provider_error"
        billed = exc.may_be_billed
    except TimeoutError:
        reason, billed = "timeout", sent
    except asyncio.CancelledError:
        reason, billed = "cancelled", sent
    except Exception:
        reason, billed = "provider_error", sent
    await asyncio.to_thread(
        finish,
        s,
        identity,
        v,
        mode,
        config,
        answer,
        reason,
        billed,
        int((perf_counter() - started) * 1000),
    )


@router.post("/reports")
async def create(body: Start, request: Request, s=Depends(private)):
    p = Policy.load()
    mode, model, selected = provider(request, p)
    row, v, launch = await asyncio.to_thread(
        reserve,
        s,
        body.snapshot_id,
        mode,
        model,
        p,
        getattr(request.app.state, "ai_mock_limit", 500),
        request_key(request, body.request_id) if body.request_id else None,
    )
    if launch:
        task = asyncio.create_task(generate(s, row["id"], v, mode, p, selected))
        request.app.state.ai_tasks.add(task)

        def finished(f):
            request.app.state.ai_tasks.discard(f)
            if not f.cancelled():
                f.exception()  # don't print raw request data from background task exceptions

        task.add_done_callback(finished)
    return reply(job=row)


@router.get("/jobs/by-request/{key}")
def recover_request(request: Request, key: Ident, s=Depends(private)):
    with transaction(s.db, False) as sql:
        row = request_job(sql, request_key(request, key))
        return reply(job=public(row) if row else None)


@router.get("/jobs/{key}")
def progress(key: Ident, s=Depends(private)):
    with transaction(s.db, False) as sql:
        return reply(job=public(job(sql, key)))


@router.post("/jobs/{key}/cancel")
def cancel(key: Ident, s=Depends(private)):
    with transaction(s.db) as sql:
        sql("UPDATE ai_job SET cancel=1,reason='cancelled' WHERE state='running' AND id=?", (key,))
        return reply(job=public(job(sql, key)))


@router.get("/reports")
def history(
    before: int = Query(2**53 - 1, ge=1, le=2**53 - 1),
    limit: int = Query(15, ge=1, le=30),
    s=Depends(private),
):
    with transaction(s.db, False) as sql:
        rows = sql(
            "SELECT seq,body FROM ai_report WHERE seq<? ORDER BY seq DESC LIMIT ?",
            (before, limit + 1),
        ).all()
        return reply(
            items=[read_report(row.body) for row in rows[:limit]],
            next=rows[limit - 1].seq if len(rows) > limit else None,
        )


@router.get("/reports/{key}")
def detail(key: Ident, current: bool = Query(False), s=Depends(private)):
    with transaction(s.db, False) as sql:
        body = sql("SELECT body FROM ai_report WHERE id=?", (key,)).scalar()
        if not body:
            raise LookupError
        value = read_report(body)
        snapshot_data = saved_snapshot(sql, value.snapshot_id) if current else None
    if snapshot_data is not None and (
        not snapshot_data["coherent"] or guard_state(s, now()) != snapshot_data["anchor"]
    ):
        value = value.model_copy(update={"expires_at": min(value.expires_at, now())})
    return reply(report=value)
