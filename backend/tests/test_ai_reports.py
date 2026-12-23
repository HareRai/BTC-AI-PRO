"""Synthetic evidence only: uses the real app routes, migrations and job coordinator."""

import asyncio
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from test_strategy import AT, QUOTE, sample
from test_strategy import runner as runner

from app.ai import api, report
from app.ai.provider import MockAIProvider, ProviderError
from app.main import Feed, create_app
from app.monitor.store import transaction


@pytest.fixture
def owner(runner, monkeypatch):
    c = runner.c
    monkeypatch.setattr(
        c,
        "status",
        lambda: dict(
            valid=True,
            state="live",
            connection="connected",
            session=1,
            asOf=AT,
        ),
    )
    data = sample()
    monkeypatch.setattr(report.engine, "run", lambda *a, **kw: data)
    monkeypatch.setattr(report, "now", lambda: AT)
    monkeypatch.setattr(api, "now", lambda: AT)
    monkeypatch.setattr(
        runner,
        "summary",
        lambda: dict(
            ready=True,
            candidates=[],
            reasons=[],
            as_of=AT,
            blocks=[],
        ),
    )
    token = "a" * 64
    monkeypatch.setenv("BTC_PRIVATE_OWNER_SHA256", sha256(token.encode()).hexdigest())
    for name in ("AI_ENABLED", "AI_PROVIDER", "AI_EXTERNAL_AUTHORIZED", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    app = create_app(Feed())
    app.state.strategies = runner
    api.create_state(app, runner.db)
    with api.private.__globals__["guard"]:
        api.private.__globals__["requests"].clear()
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + token
        yield client, app, data


def request(client, method, route, **kw):
    return client.request(method, "/api/v1/ai/" + route, **kw)


def get(client, route):
    r = request(client, "GET", route)
    assert r.status_code == 200, r.text
    return r.json()


def post(client, route, body=None):
    r = request(client, "POST", route, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def until(client, job, expected="complete"):
    for _ in range(200):
        x = get(client, "jobs/" + job["id"])["job"]
        if x["state"] == expected:
            return x
        time.sleep(0.01)
    pytest.fail(x)


def test_local_default_immutable_history_and_auth(owner, runner):
    client, _, _ = owner
    assert request(client, "GET", "status", headers={"Authorization": "invalid"}).status_code == 403
    status = get(client, "status")
    assert status["version"] == "0.7.0"
    assert status["enabled"] is False and status["reason"] == "disabled"
    assert status["usage"]["real"] == 0
    r = get(client, "local")["report"]
    assert r == get(client, "local")["report"]
    assert r["validation_status"] == "rule" and r["provider"] == "local"
    assert len([x for x in r["sections"] if x["id"].startswith("frame:")]) == 8
    assert len([x for x in r["sections"] if x["id"].startswith("strategy:")]) == 6
    assert "暂无有效策略" in next(x["text"] for x in r["sections"] if x["id"] == "risk")
    assert get(client, "reports/" + r["report_id"])["report"] == r
    assert get(client, "reports?limit=1")["items"] == [r]
    assert request(client, "GET", "local?backtest_id=nope").status_code == 404
    assert request(client, "GET", "reports/" + "0" * 64).status_code == 404
    assert request(client, "GET", "jobs/" + "0" * 64).status_code == 404
    assert request(client, "GET", "reports?limit=100").status_code == 422
    assert request(client, "POST", "reports", content="x" * 4097).status_code == 413
    assert (
        request(
            client, "POST", "reports", json={"snapshot_id": r["snapshot_id"], "key": "bad"}
        ).status_code
        == 422
    )
    with pytest.raises(IntegrityError), transaction(runner.db) as sql:
        sql("UPDATE ai_snapshot SET expires=?", (AT + 1,))
    j = post(client, "reports", {"snapshot_id": r["snapshot_id"]})["job"]
    assert j["state"] == "complete" and j["reason"] == "disabled"
    fallback = get(client, "reports/" + j["report_id"])["report"]
    assert fallback["validation_status"] == "fallback" and fallback["sections"] == r["sections"]
    first = get(client, "reports?limit=1")
    assert get(client, "reports?limit=1&before=" + str(first["next"]))["items"] == [r]


def test_mock_atomic_idempotency_and_no_transport_without_opt_in(owner):
    client, app, _ = owner
    app.state.ai_provider = MockAIProvider()
    r = get(client, "local")["report"]
    with ThreadPoolExecutor(5) as pool:
        jobs = list(
            pool.map(
                lambda _: post(client, "reports", {"snapshot_id": r["snapshot_id"]})["job"],
                range(5),
            )
        )
    assert len({x["id"] for x in jobs}) == 1
    j = until(client, jobs[0])
    assert j["reason"] is None
    output = get(client, "reports/" + j["report_id"])["report"]
    assert output["provider"] == "mock" and output["validation_status"] == "verified"
    assert {x["id"]: x["text"] for x in output["sections"]} == {
        x["id"]: x["text"] for x in r["sections"]
    }
    u = get(client, "status")["usage"]
    assert u["simulated"] == 1 and u["real"] == 0
    app.state.ai_mock_limit = 0
    assert (
        post(client, "reports", {"snapshot_id": r["snapshot_id"]})["job"]["reason"]
        == "budget_exhausted"
    )


@pytest.mark.parametrize(
    "failure", ["timeout", "rejected", "wrong", "oversized", "provider", "alias"]
)
def test_mock_fallbacks_discard_entire_payload(owner, failure):
    client, app, _ = owner

    class Fixture(MockAIProvider):
        async def explain(self, key, ids):
            base = await super().explain(key, ids)
            if failure == "timeout":
                raise TimeoutError
            if failure == "rejected":
                raise ProviderError("provider_429", True)
            if failure == "provider":
                raise RuntimeError("should-not-leak")
            if failure == "alias":
                raise ProviderError("bad text", False)
            if failure == "oversized":
                return replace(base, input_tokens=99999999)
            return replace(base, order=tuple(["not-allowed", *ids[1:]]))

    app.state.ai_provider = Fixture()
    r = get(client, "local")["report"]
    j = until(client, post(client, "reports", {"snapshot_id": r["snapshot_id"]})["job"])
    output = get(client, "reports/" + j["report_id"])["report"]
    assert output["validation_status"] == "fallback" and output["provider"] == "local"
    assert output["sections"] == r["sections"]
    assert output["fallback_reason"]
    assert "should-not-leak" not in str(output)


def test_cancel_and_stale_no_charge(owner, monkeypatch):
    client, app, _ = owner

    class Slow(MockAIProvider):
        async def explain(self, key, ids):
            await asyncio.sleep(0.5)
            return await super().explain(key, ids)

    app.state.ai_provider = Slow()
    r = get(client, "local")["report"]
    queued = post(client, "reports", {"snapshot_id": r["snapshot_id"]})["job"]
    assert post(client, "jobs/" + queued["id"] + "/cancel", {})["job"]["state"] == "cancelled"
    time.sleep(0.65)
    assert until(client, queued, expected="cancelled")["report_id"] is None
    monkeypatch.setattr(api, "now", lambda: AT + 20_000)
    app.state.ai_mock_limit = 17
    blocked = post(client, "reports", {"snapshot_id": r["snapshot_id"]})["job"]
    assert blocked["reason"] == "snapshot_expired"
    assert get(client, "status")["usage"]["real"] == 0


def test_quality_blocks_and_nonfinite_are_not_facts(owner, runner):
    client, _, data = owner
    data["frames"]["4h"]["analysis_validity"] = False
    data["frames"]["4h"]["indicators"]["atr"] = float("inf")
    data["frames"]["4h"]["support_zones"] = [{"active": True, "low": 49_950, "high": 50_025}]
    data.update(critical_conflict=True, conflicts=["试验冲突"], missing=["4h"])
    runner.c.item = lambda k: (
        (QUOTE | {"time": AT + 1}) if k == "price" else {"state": "unavailable"}
    )
    r = get(client, "local")["report"]
    text = str(r)
    assert "Infinity" not in text and "inf" not in text.lower()
    assert "试验冲突" in text and "最新成交价格不可用" in text
    assert "观望" in text
    assert report.clean({"in": float("nan"), "out": [False, 0, "a\nb"]}) == {
        "in": None,
        "out": [False, 0, "ab"],
    }


def test_recovery_and_migration_preserve_core(owner, runner):
    client, _, _ = owner
    value = get(client, "local")["report"]
    with transaction(runner.db) as sql:
        sql(
            """INSERT INTO ai_job(id,snapshot,at,expires,state,provider,policy,reserve,sent)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            ("x", value["snapshot_id"], AT, AT + 1, "running", "openai", "1", 91, 1),
        )
    api.recovery(runner.db)
    with transaction(runner.db, False) as sql:
        result = api.job(sql, "x")
        assert (result["state"], result["reason"], result["unknown"], result["charged"]) == (
            "failed",
            "interrupted",
            91,
            91,
        )
    command.downgrade(Config("alembic.ini"), "0008")
    with transaction(runner.db, False) as sql:
        assert sql("SELECT count(*) FROM monitor_signal").scalar() == 0
        assert not sql("SELECT name FROM sqlite_master WHERE name='ai_job'").scalar()
    command.upgrade(Config("alembic.ini"), "head")
    assert get(client, "status")["usage"]["real"] == 0


def test_backtest_evidence_allowlist_and_zero_trades():
    class SQL:
        def mappings(self):
            return self

        def first(self):
            raw = {
                "config": {"start": 10, "end": 20, "profile": {"capital": 1234321}},
                "metrics": {"trades": 0, "win_rate": 0.75, "total_return": 0},
                "validation": {"holdout": {"trades": 0}},
                "version": "0.5",
                "limits": ["样本不足"],
            }
            return {"state": "已完成", "report": json.dumps(raw), "checksum": "fake"}

        def __call__(self, stmt, params):
            assert re.search(r"id=\?", stmt)
            return self

    x = report.copy_backtest(SQL(), "fixture")
    assert x["metrics"]["win_rate"] is None and "1234321" not in str(x)
    assert report.copy_backtest(SQL(), None) is None


def test_stale_projection_while_history_retains_original(owner, monkeypatch):
    client, _, _ = owner
    r = get(client, "local")["report"]
    original = report.guard_state

    def changed(s, at):
        return original(s, at) | {"state": "limited"}

    monkeypatch.setattr(api, "guard_state", changed)
    latest = get(client, "reports/" + r["report_id"] + "?current=true")["report"]
    assert latest["expires_at"] == AT
    assert get(client, "reports/" + r["report_id"])["report"] == r


def test_capture_race_hides_stale_candidates(owner, runner, monkeypatch):
    client, _, data = owner
    original = report.guard_state
    states = iter(["live", "limited"])
    monkeypatch.setattr(
        report, "guard_state", lambda s, at: original(s, at) | {"state": next(states)}
    )
    data["frames"]["4h"]["market_structure"]["breaks"] = []
    r = get(client, "local")["report"]
    assert any("采样期间行情或风控变化，请刷新" in x["text"] for x in r["sections"])
    with transaction(runner.db, False) as sql:
        v = api.saved_snapshot(sql, r["snapshot_id"])
        assert not v["coherent"] and not v["active"] and not v["strategy_ready"]


def test_local_report_specific_verified_price_and_bear_notes(owner, runner):
    client, _, data = owner
    data["frames"]["1h"]["trend"]["direction"] = -1
    old = runner.c.item
    runner.c.item = lambda k: (
        {
            "state": "live",
            "time": AT,
            "source": "BingX REST",
            "data": {"bids": [["49950", "1"]], "asks": [["50050", "1"]]},
        }
        if k == "depth"
        else old(k)
    )
    r = get(client, "local")["report"]
    assert "49950 / 50050" in r["sections"][0]["text"]
    assert "1h" in next(x["text"] for x in r["sections"] if x["id"] == "bear")


def test_snapshot_checksum_corruption_is_rejected(owner, runner):
    client, _, _ = owner
    key = "b" * 64
    with transaction(runner.db) as sql:
        sql(
            "INSERT INTO ai_snapshot VALUES(?,?,?,?)",
            (key, AT, AT + 1000, json.dumps({"snapshot_id": key, "bad": True})),
        )
    r = request(client, "POST", "reports", json={"snapshot_id": key})
    assert r.status_code == 409
