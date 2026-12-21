"""Manual free runner. Real REST archives, live public WS and HTTP application."""

import hashlib
import json
import os
import resource
import secrets
import time
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from app.archive import now
from app.backtest.data import Snapshot
from app.backtest.jobs import db, source
from app.main import create_app
from app.market import STEPS
from app.strategy.config import NAMES

BASE = "/api/v1/backtests"


def manifest():
    files = [
        *Path("app").rglob("*.py"),
        *Path("migrations").rglob("*.py"),
        Path("requirements.txt"),
        Path("requirements-dev.txt"),
        Path(__file__).relative_to(Path.cwd()),
    ]
    return {str(x): hashlib.sha256(x.read_bytes()).hexdigest() for x in sorted(files)}


def log(kind, **fields):
    print(
        json.dumps(
            dict(utc=now(), event=kind, **fields), ensure_ascii=False, separators=(",", ":")
        ),
        flush=True,
    )


def profile():
    return dict(
        capital="10000",
        risk="0.5",
        cap="50",
        notional="5000",
        leverage="1",
        min_rr="1",
        fee="0.06",
        slip="0.03",
        funding="0.05",
        max_rank="98",
        max_active=1,
        minutes=15,
        shares=[50, 30, 20],
        enabled=NAMES,
    )


def main():
    if not __debug__ or not os.getenv("BTC_DB"):
        raise RuntimeError("dedicated migrated database required")
    with db() as conn:
        for table in ("backtest_run", "market_candles", "strategy_ticket"):
            assert not conn.execute("SELECT 1 FROM " + table + " LIMIT 1").fetchone()
    path, version, commit = source()
    sha = manifest()
    data = Snapshot(path, version)
    end = data.end
    data.check(end - 86400000, end)
    log("boot", sha=sha, commit=commit, quality=data.quality)
    token = secrets.token_hex(32)
    os.environ["BTC_PRIVATE_OWNER_SHA256"] = hashlib.sha256(token.encode()).hexdigest()
    app = create_app()
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + token
        c = app.state.collector
        scheduler = app.state.strategies
        for _ in range(300):
            if c.status()["valid"] and len(c.acks) == 9 and scheduler.stats["assessments"]:
                break
            time.sleep(1)
        else:
            raise TimeoutError("market warm-up")
        gen = c.generation
        calls = 0
        high = 0.0

        def call(method, suffix="", body=None):
            nonlocal calls, high
            tick = time.monotonic()
            resp = client.request(method, BASE + suffix, json=body)
            high = max(high, time.monotonic() - tick)
            calls += 1
            if resp.status_code != 200:
                raise RuntimeError((method, suffix, resp.status_code))
            return resp.json()

        def new(seed, minutes):
            return call(
                "POST",
                body=dict(
                    start=end - minutes * 60000,
                    end=end,
                    profile=profile(),
                    seed=seed,
                    cadence="5m",
                    research=minutes == 720,
                ),
            )["id"]

        def sample(i):
            assert client.get("/health").status_code == 200
            assert c.generation == gen and len(c.acks) == 9 and c.state == "connected"
            stats = {
                k: c.stats[k] for k in ("trades", "heartbeat", "limits", "disconnects", *STEPS)
            }
            items = call("GET", "?limit=100")["items"]
            with db() as conn:
                rows = conn.execute("SELECT count(*) FROM backtest_row").fetchone()[0]
                assert not conn.execute("SELECT count(*) FROM strategy_ticket").fetchone()[0]
            log(
                "minute",
                i=i,
                session=gen,
                acks=len(c.acks),
                market=stats,
                live=c.status()["state"],
                cycles=scheduler.stats["cycles"],
                exceptions=scheduler.stats["exceptions"],
                states=Counter(x["state"] for x in items),
                rows=rows,
                api=calls,
                max_request_s=high,
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                cpu_s=time.process_time(),
                db_bytes=Path(os.environ["BTC_DB"]).stat().st_size,
            )
            return stats

        start = time.monotonic()
        prev = sample(0)
        done = []
        for minute in range(1, 121):
            if minute % 5 == 1:
                a = new(minute, 720)
                b = new(minute, 180)
                cancel = new(minute, 240)
                assert call("GET", "/" + cancel)["run"]["state"] == "等待执行"
                call("POST", "/" + cancel + "/cancel")
                assert call("GET", "/" + cancel)["run"]["state"] == "已取消"
                invalid = new(minute, 730 * 1440)
                done.extend([a, b])
                log("batch", i=minute, queued=[a, b], cancelled=cancel, missing=invalid)
            time.sleep(max(0, start + 60 * minute + 1 - time.monotonic()))
            stats = sample(minute)
            assert all(stats[k] > prev[k] for k in ("trades", "heartbeat", *STEPS))
            prev = stats
            if minute % 5 == 0:
                assert all(call("GET", "/" + k)["run"]["state"] == "已完成" for k in (a, b))
                failed = call("GET", "/" + invalid)["run"]
                assert failed["state"] == "已失败" and "预热" in failed["error"]
                report = call("GET", "/" + a + "/metrics")
                log(
                    "verified",
                    i=minute,
                    checksum=report["checksum"],
                    trades=report["data"]["trades"],
                    error=failed["error"],
                )
        seconds = time.monotonic() - start
        assert seconds >= 7200 and not scheduler.stats["exceptions"] and manifest() == sha
        log("complete", seconds=seconds, completed=len(done), api=calls, session=c.generation)


if __name__ == "__main__":
    main()
