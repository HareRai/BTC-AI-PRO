"""Targeted PR #8 job/ledger verification on a pinned archive. No live feed or download."""

import hashlib
import json
import os
import resource
import secrets
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from check_phase5 import BASE, manifest, profile
from fastapi.testclient import TestClient

from app.backtest.data import digest
from app.backtest.jobs import Queue, db
from app.main import Feed, create_app


def run(path, revision, baseline):
    if not __debug__:
        raise ValueError("checks must be enabled")
    start = time.time()
    quality = json.loads((baseline / "quality.json").read_text())
    old = json.loads((baseline / "soak.jsonl").read_text().splitlines()[0])
    previous = json.loads((baseline / "verified.json").read_text())
    assert digest(baseline / "soak.jsonl") == previous["log_sha256"]
    source = manifest()
    assert source.keys() == old["sha"].keys()
    changed = sorted(k for k in source if source[k] != old["sha"][k])
    sha = digest(path)
    assert sha == quality["verified"]["version"]
    end = quality["header"]["end"]
    token = secrets.token_hex(32)
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(
            BTC_DB=str(Path(root) / "isolated.db"),
            BTC_HISTORY=str(path.resolve()),
            BTC_GIT_SHA=revision,
            BTC_HISTORY_SHA256=sha,
            BTC_PRIVATE_OWNER_SHA256=hashlib.sha256(token.encode()).hexdigest(),
        )
        command.upgrade(Config("alembic.ini"), "head")
        app = create_app(Feed())
        app.state.strategies = SimpleNamespace()
        q = Queue()
        with TestClient(app) as client:
            client.headers["Authorization"] = "Bearer " + token

            def send(minutes):
                reply = client.post(
                    BASE,
                    json=dict(
                        profile=profile(),
                        start=end - minutes * 60000,
                        end=end,
                        seed=42,
                        research=minutes == 720,
                    ),
                )
                assert reply.status_code == 200
                return BASE + "/" + reply.json()["id"]

            a, b, c, missing = map(send, [720, 180, 240, 730 * 1440])
            assert send(720) == a
            assert client.post(c + "/cancel").status_code == 200
            q.start()
            checks = 0
            try:
                for _ in range(600):
                    assert client.get("/health").status_code == 200
                    checks += 1
                    if client.get(missing + "/progress").json()["run"]["finished"]:
                        break
                    time.sleep(2)
                states = [client.get(u).json()["run"] for u in (a, b, c, missing)]
                outcomes = [r["state"] for r in states]
                assert outcomes == ["已完成", "已完成", "已取消", "已失败"], outcomes
                assert "预热" in states[-1]["error"]
                checksums = []
                for url in (a, b):
                    response = client.get(url + "/report").json()
                    body = response["data"]
                    assert body["engine"] == "minute-3" and body["commit"] == revision
                    assert body["snapshot"]["version"] == sha
                    assert body["incidents"] == client.get(url + "/export").json()["incidents"]
                    assert client.get(url + "/export?format=incidents").text.startswith(
                        "seq,at,minute"
                    )
                    checksums.append(response["checksum"])
                for url in (c, missing):
                    assert client.get(url + "/report").status_code == 409
                with db() as conn:
                    count = conn.execute("SELECT COUNT(*) FROM backtest_row").fetchone()[0]
                    assert not conn.execute("SELECT 1 FROM strategy_ticket").fetchone()
                    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            finally:
                q.close()
    return dict(
        offline=True,
        live_feed=False,
        started=start,
        ended=time.time(),
        sha=revision,
        archive=sha,
        checksums=checksums,
        outcomes=outcomes,
        rows=count,
        health_calls=checks,
        child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        old_soak=old["commit"],
        changed_since_soak=changed,
        source=source,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])), ensure_ascii=False, indent=2
        )
    )
