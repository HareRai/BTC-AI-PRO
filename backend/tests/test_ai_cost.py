"""Isolated SQLite cost accounting and reservation tests; no model calls."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from threading import Barrier

import pytest
from test_strategy import AT, sample
from test_strategy import runner as runner

from app.ai import api, cost, report
from app.ai.cost import M, Policy, denial, dollars, integer, meter, periods
from app.ai.provider import ProviderError, ProviderResult
from app.monitor.store import transaction
from app.strategy.repository import dump


def ms(year, month, day, hour=0):
    return int(datetime(year, month, day, hour, tzinfo=UTC).timestamp() * 1000)


VALID = Policy(
    enabled=True,
    provider="openai",
    leased=True,
    model="configured-model",
    secret="purely-test-value",
    timeout=5,
    max_input=4096,
    max_output=64,
    daily_requests=10,
    monthly_requests=20,
    daily_budget=M,
    monthly_budget=2 * M,
    in_price=M,
    out_price=3 * M,
)

ENVIRONMENT = {
    "AI_ENABLED": "1",
    "AI_PROVIDER": "openai",
    "AI_EXTERNAL_AUTHORIZED": "1",
    "OPENAI_MODEL": "configured-model",
    "OPENAI_API_KEY": "purely-test-value",
    "AI_TIMEOUT_SECONDS": "5",
    "AI_MAX_INPUT_TOKENS": "4096",
    "AI_MAX_OUTPUT_TOKENS": "64",
    "AI_DAILY_REQUEST_LIMIT": "10",
    "AI_MONTHLY_REQUEST_LIMIT": "20",
    "AI_DAILY_BUDGET": "1.000000",
    "AI_MONTHLY_BUDGET": "2",
    "AI_INPUT_USD_PER_MILLION": "1",
    "AI_OUTPUT_USD_PER_MILLION": "3.0",
}


def test_default_zero_and_authorized_environment(monkeypatch):
    for key in ENVIRONMENT:
        monkeypatch.delenv(key, raising=False)
    default = Policy.load()
    assert default.reason() == "disabled"
    assert default.provider == "local" and not default.leased
    assert default.daily_budget == default.monthly_budget == 0
    for key, value in ENVIRONMENT.items():
        monkeypatch.setenv(key, value)
    authorized = Policy.load()
    assert authorized == VALID and authorized.reason() is None
    assert "purely-test-value" not in repr(authorized)
    assert authorized.price(2, 4) == 14
    assert authorized.worst() == 4096 + 64 * 3
    assert replace(authorized, in_price=1, out_price=1).price(1, 1) == 1


@pytest.mark.parametrize(
    ("value", "number"),
    [
        ("01", 1),
        ("10", 10),
        ("11", 0),
        ("-1", 0),
        (" 1", 0),
        ("1e1", 0),
        ("NaN", 0),
        ("1111111111", 0),
        ("１", 0),
        ("", 0),
    ],
)
def test_integer_bounds(monkeypatch, value, number):
    monkeypatch.setenv("AI_DAILY_REQUEST_LIMIT", value)
    assert integer("AI_DAILY_REQUEST_LIMIT", 3, 10) == number


@pytest.mark.parametrize(
    ("value", "number"),
    [
        ("0", 0),
        ("1234.123456", 1_234_123_456),
        ("1.000001", 1_000_001),
        ("1.0000001", 0),
        ("-1", 0),
        ("Infinity", 0),
        ("1e2", 0),
        ("10000000", 0),
        (" 1", 0),
    ],
)
def test_decimal_bounds(monkeypatch, value, number):
    monkeypatch.setenv("AI_DAILY_BUDGET", value)
    assert dollars("AI_DAILY_BUDGET") == number


def test_decimal_parse_failure_is_closed(monkeypatch):
    monkeypatch.setenv("AI_DAILY_BUDGET", "1")

    def unable_to_convert(_):
        raise cost.InvalidOperation

    monkeypatch.setattr(cost, "D", unable_to_convert)
    assert dollars("AI_DAILY_BUDGET") == 0


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"enabled": False}, "disabled"),
        ({"provider": "third-party"}, "disabled"),
        ({"leased": False}, "not_authorized"),
        ({"secret": ""}, "unconfigured"),
        ({"model": "https://elsewhere.invalid/"}, "unconfigured"),
        ({"monthly_requests": 0}, "budget_exhausted"),
        ({"daily_requests": 0}, "budget_exhausted"),
        ({"daily_budget": 0}, "budget_exhausted"),
        ({"monthly_budget": 0}, "budget_exhausted"),
        ({"in_price": 0}, "budget_exhausted"),
        ({"out_price": 0}, "budget_exhausted"),
        ({"timeout": 0}, "invalid_config"),
        ({"max_input": 0}, "invalid_config"),
        ({"max_output": 63}, "invalid_config"),
    ],
)
def test_policy_requires_every_gate(change, reason):
    assert replace(VALID, **change).reason() == reason


def insert_job(
    sql,
    ident,
    when,
    provider="openai",
    state="running",
    *,
    reserve=0,
    charged=0,
    unknown=0,
    reason=None,
    sent=0,
    input_tokens=0,
    output_tokens=0,
    duration=0,
):
    sql("INSERT OR IGNORE INTO ai_snapshot VALUES ('synthetic',0,0,'{}')")
    sql(
        """INSERT INTO ai_job(id,snapshot,at,expires,state,provider,policy,reserve,charged,unknown,
                               reason,sent,input_tokens,output_tokens,duration_ms)
           VALUES (?,'synthetic',?,0,?,?,'synthetic',?,?,?,?,?,?,?,?)""",
        (
            ident,
            when,
            state,
            provider,
            reserve,
            charged,
            unknown,
            reason,
            sent,
            input_tokens,
            output_tokens,
            duration,
        ),
    )


def test_utc_rollovers_and_meter_uses_reserve_not_charged_for_running(runner):
    feb = ms(2028, 2, 1)
    leap = ms(2028, 2, 29, 12)
    march = ms(2028, 3, 1)
    assert periods(leap) == (ms(2028, 2, 29), feb)
    assert periods(march - 1) == (ms(2028, 2, 29), feb)
    assert periods(march) == (march, march)
    with transaction(runner.db) as sql:
        insert_job(sql, "too-old", feb - 1, reserve=12345, sent=1)
        insert_job(sql, "old-but-this-month", feb, reserve=111, sent=1)
        insert_job(
            sql,
            "success",
            leap,
            state="complete",
            reserve=90,
            charged=24,
            sent=1,
            input_tokens=12,
            output_tokens=4,
            duration=12,
        )
        insert_job(
            sql,
            "unknown",
            leap,
            state="failed",
            reserve=40,
            charged=40,
            unknown=40,
            sent=1,
            reason="timeout",
            duration=10,
        )
        insert_job(sql, "pending", leap, reserve=13, charged=777)
        insert_job(sql, "mock", leap, "mock", reserve=193, sent=1)
        real = meter(sql, leap, "openai")
        assert real == {
            "daily": 3,
            "monthly": 4,
            "day_cost": 77,
            "month_cost": 188,
            "unknown": 40,
            "input_tokens": 12,
            "output_tokens": 4,
            "success": 1,
            "failures": 1,
            "sent": 3,
            "duration_ms": 22,
        }
        mock = meter(sql, leap, "mock")
        assert mock["daily"] == mock["monthly"] == mock["sent"] == 1
        assert mock["month_cost"] == 193
        assert not any(meter(sql, march, "openai").values())
        assert denial(sql, replace(VALID, daily_requests=3), leap) == "request_limit"
        assert denial(sql, replace(VALID, monthly_requests=4), leap) == "request_limit"
        assert (
            denial(sql, replace(VALID, daily_budget=77 + VALID.worst() - 1), leap)
            == "budget_exhausted"
        )
        assert (
            denial(sql, replace(VALID, monthly_budget=188 + VALID.worst() - 1), leap)
            == "budget_exhausted"
        )
        assert denial(sql, replace(VALID, daily_budget=77 + VALID.worst()), leap) is None
        assert denial(sql, replace(VALID, monthly_budget=188 + VALID.worst()), leap) is None
        assert denial(sql, replace(VALID, enabled=False), leap) == "disabled"
        assert (
            denial(sql, replace(VALID, enabled=False), leap, "mock", mock_limit=1)
            == "budget_exhausted"
        )
        assert denial(sql, replace(VALID, enabled=False), leap, "mock", mock_limit=2) is None


def snapshots(runner, monkeypatch, variants):
    monkeypatch.setattr(api, "now", lambda: AT)
    monkeypatch.setattr(report, "now", lambda: AT)
    monkeypatch.setattr(report.engine, "run", lambda *_: sample())
    data = report.snapshot(runner)
    assert data["coherent"]
    values = []
    with transaction(runner.db) as sql:
        for idx in range(variants):
            stable = {**data, "data_as_of": AT - idx}
            stable.pop("snapshot_id")
            key = report.hashes(stable)
            stable["snapshot_id"] = key
            sql(
                "INSERT INTO ai_snapshot VALUES(?,?,?,?)",
                (key, AT, stable["expires_at"], dump(stable)),
            )
            values.append(stable)
    return values


def test_concurrent_distinct_requests_cannot_double_reserve(runner, monkeypatch):
    vals = snapshots(runner, monkeypatch, 2)
    exactly_one = replace(VALID, daily_budget=VALID.worst())
    gate = Barrier(2)

    def go(v):
        gate.wait(timeout=3)
        return api.reserve(runner, v["snapshot_id"], "openai", exactly_one.model, exactly_one, 500)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(go, vals))
    launches = [(j, v) for j, v, launch in outcomes if launch]
    assert len(launches) == 1
    j, v = launches[0]
    assert next(row for row, _, start in outcomes if not start)["reason"] == "budget_exhausted"
    repeated, _, launch = api.reserve(
        runner, v["snapshot_id"], "openai", exactly_one.model, exactly_one, 500
    )
    assert repeated == j and not launch
    with transaction(runner.db, False) as sql:
        bill = meter(sql, AT, "openai")
        assert bill["day_cost"] == exactly_one.worst() and bill["daily"] == 1 and bill["sent"] == 0

    assert api.start_transport(runner, j["id"], v) is None
    api.finish(runner, j["id"], v, "openai", exactly_one, None, "provider_timeout", True, 55)
    with transaction(runner.db, False) as sql:
        bill = meter(sql, AT, "openai")
        assert bill["day_cost"] == bill["unknown"] == exactly_one.worst()
        assert bill["duration_ms"] == 55 and bill["sent"] == bill["failures"] == 1


def test_recovery_holds_only_uncertain_sends_and_separates_mock(runner, monkeypatch):
    sent, spare, mock = snapshots(runner, monkeypatch, 3)
    first, _, launch = api.reserve(runner, sent["snapshot_id"], "openai", VALID.model, VALID, 500)
    assert launch and api.start_transport(runner, first["id"], sent) is None
    second, _, launch = api.reserve(runner, spare["snapshot_id"], "openai", VALID.model, VALID, 500)
    assert launch
    api.recovery(runner.db)
    with transaction(runner.db, False) as sql:
        assert api.job(sql, first["id"])["unknown"] == VALID.worst()
        assert api.job(sql, second["id"])["unknown"] == 0
        assert meter(sql, AT, "openai")["month_cost"] == VALID.worst()
    j, _, launch = api.reserve(runner, mock["snapshot_id"], "mock", "mock", VALID, 500)
    assert launch and api.start_transport(runner, j["id"], mock) is None
    order = tuple(
        x.id for x in report.make_report(mock).sections if x.id.startswith(("frame:", "strategy:"))
    )
    result = ProviderResult(order, "mock", 10, 2, 3, True)
    api.finish(runner, j["id"], mock, "mock", VALID, result, None, False, 10)
    with transaction(runner.db, False) as sql:
        simulation = meter(sql, AT, "mock")
        assert simulation["sent"] == simulation["success"] == 1
        assert simulation["input_tokens"] == 2 and simulation["output_tokens"] == 3
        assert simulation["month_cost"] == simulation["unknown"] == 0
        live = meter(sql, AT, "openai")
        assert live["sent"] == 1 and live["input_tokens"] == live["output_tokens"] == 0
        assert live["month_cost"] == live["unknown"] == VALID.worst()


def test_cleaning_history_cannot_reopen_active_month_budget(runner):
    month_start = ms(2026, 1, 1)
    late = ms(2026, 1, 31, 12)
    next_month = ms(2026, 2, 1, 12)
    with transaction(runner.db) as sql:
        insert_job(sql, "prev", month_start - 1, state="complete", charged=1, sent=1)
        insert_job(
            sql,
            "current",
            month_start,
            state="failed",
            charged=VALID.daily_budget,
            unknown=VALID.daily_budget,
            reason="timeout",
            sent=1,
        )
        api.cleanup(sql, late)
        assert not sql("SELECT id FROM ai_job WHERE id='prev'").scalar()
        assert sql("SELECT id FROM ai_job WHERE id='current'").scalar() == "current"
        assert meter(sql, late, "openai")["month_cost"] == VALID.daily_budget
        assert (
            denial(sql, replace(VALID, monthly_budget=VALID.daily_budget), late)
            == "budget_exhausted"
        )
        api.cleanup(sql, next_month)
        assert not sql("SELECT id FROM ai_job WHERE id='current'").scalar()


def test_preflight_rejection_is_not_counted_as_a_real_call(runner, monkeypatch):
    (v,) = snapshots(runner, monkeypatch, 1)
    job, _, start = api.reserve(runner, v["snapshot_id"], "openai", VALID.model, VALID, 500)
    assert start

    class LocalPreflightReject:
        async def explain(self, snapshot_id, evidence):
            assert snapshot_id == v["snapshot_id"] and evidence
            raise ProviderError("input_limit")

    asyncio.run(api.generate(runner, job["id"], v, "openai", VALID, LocalPreflightReject()))
    with transaction(runner.db, False) as sql:
        result = meter(sql, AT, "openai")
        assert result["daily"] == result["failures"] == 1
        assert result["sent"] == result["month_cost"] == result["unknown"] == 0
        assert api.job(sql, job["id"])["reason"] == "input_limit"
