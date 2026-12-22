"""Private mobile recovery contract: all invocations use marked local fixtures."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

from test_ai_reports import get, request
from test_ai_reports import owner as owner
from test_strategy import runner as runner

from app.ai import api
from app.ai.provider import MockAIProvider
from app.monitor.store import transaction

REQUEST = "c" * 64


def test_pending_lookup_acceptance_and_concurrent_retry(owner, runner):
    client, app, _ = owner

    class SlowMock(MockAIProvider):
        calls = 0

        async def explain(self, key, ids):
            self.calls += 1
            await asyncio.sleep(0.1)
            return await super().explain(key, ids)

    adapter = SlowMock()
    app.state.ai_provider = adapter
    route = "jobs/by-request/" + REQUEST
    assert get(client, route)["job"] is None
    snapshot = get(client, "local")["report"]["snapshot_id"]
    body = dict(snapshot_id=snapshot, request_id=REQUEST)

    def submit(_):
        r = request(client, "POST", "reports", json=body)
        assert r.status_code == 200
        return r.json()["job"]["id"]

    with ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(submit, range(4)))) == 1
    found = get(client, route)["job"]
    for _ in range(150):
        if found["state"] == "complete":
            break
        time.sleep(0.01)
        found = get(client, route)["job"]
    assert found["state"] == "complete" and found["report_id"]
    assert adapter.calls == 1 and get(client, "status")["usage"]["real"] == 0
    with transaction(runner.db, False) as sql:
        assert sql("SELECT count(*) FROM ai_job").scalar() == 1
    assert (
        request(client, "POST", "reports", json={**body, "snapshot_id": "e" * 64}).status_code
        == 409
    )


def test_recovery_requires_private_scope_and_survives_restart(owner, runner, monkeypatch):
    client, app, _ = owner
    route = "jobs/by-request/" + REQUEST
    snapshot = get(client, "local")["report"]["snapshot_id"]
    submission = request(
        client, "POST", "reports", json={"request_id": REQUEST, "snapshot_id": snapshot}
    )
    assert submission.status_code == 200
    original = submission.json()["job"]
    assert original["state"] == "complete" and original["reason"] == "disabled"
    api.create_state(app, runner.db)
    assert get(client, route)["job"] == original
    assert request(client, "GET", route, headers={"Authorization": "invalid"}).status_code == 403
    assert request(client, "GET", "jobs/by-request/invalid").status_code == 422

    # An owner credential rotation is not a way to discover previous request mappings.
    new = "b" * 64
    monkeypatch.setenv("BTC_PRIVATE_OWNER_SHA256", sha256(new.encode()).hexdigest())
    assert request(client, "GET", route).status_code == 403
    response = request(client, "GET", route, headers={"Authorization": "Bearer " + new})
    assert response.status_code == 200 and response.json()["job"] is None
