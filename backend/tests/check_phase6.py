"""Public BingX soak only. Temporary private app, no export of credentials or snapshots."""

import hashlib
import os
import platform
import secrets
import socket
import time
from pathlib import Path

from check_phase5 import log, manifest, profile
from fastapi.testclient import TestClient

from app.archive import now
from app.backtest.data import Snapshot
from app.backtest.jobs import db, source
from app.main import create_app
from app.market import STEPS


def hashes():
    return manifest() | {
        "tests/check_phase6.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    }


def main():
    if not __debug__ or not os.getenv("BTC_DB"):
        raise RuntimeError("dedicated database required")
    with db() as c:
        for table in (
            "market_candles",
            "strategy_ticket",
            "monitor_run",
            "monitor_config",
            "delivery",
            "backtest_run",
        ):
            assert not c.execute("SELECT 1 FROM " + table + " LIMIT 1").fetchone()
    path, version, commit = source()
    data = Snapshot(path, version)
    end = data.end
    data.check(end - 86400000, end)
    token = secrets.token_hex(32)
    os.environ["BTC_PRIVATE_OWNER_SHA256"] = hashlib.sha256(token.encode()).hexdigest()
    sha = hashes()
    log(
        "boot",
        sha=sha,
        commit=commit,
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        history=version,
    )
    app = create_app()
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + token
        c = app.state.collector
        s = app.state.strategies

        def api(path, body=None):
            r = client.request("POST" if body is not None else "GET", "/api/v1/" + path, json=body)
            if r.status_code != 200:
                raise RuntimeError("private check " + str(r.status_code))
            return r.json()

        def ready(session, assessments):
            for j in range(420):
                if (
                    c.generation >= session
                    and c.status()["valid"]
                    and len(c.acks) == 9
                    and s.contract
                    and s.stats["assessments"] > assessments
                    and s.generation == c.generation
                    and now() - s.last_watch < 5000
                ):
                    return
                if j % 30 == 0:
                    log(
                        "warmup",
                        session=c.generation,
                        state=c.status()["state"],
                        acks=len(c.acks),
                        pending=sorted(c.pending),
                        errors=list(c.error),
                        failures=dict(s.failures),
                    )
                time.sleep(1)
            raise TimeoutError("eight confirmed windows")

        api("strategies/profile", profile())
        ready(1, 0)
        gen = c.generation

        def sample(i):
            stats = api("monitor/metrics")
            feed = stats["collector"]
            counters = stats["strategy"]
            with db() as conn:
                dup = conn.execute(
                    "SELECT count(*) FROM (SELECT message FROM delivery_attempt WHERE state='server_sent' GROUP BY message HAVING count(*)>1)"
                ).fetchone()[0]
                counts = dict(
                    conn.execute("SELECT state,count(*) FROM backtest_run GROUP BY state")
                )
                signals = dict(
                    conn.execute("SELECT kind,count(*) FROM monitor_signal GROUP BY kind")
                )
                pauses = dict(
                    conn.execute("SELECT quality,count(*) FROM monitor_run GROUP BY quality")
                )
                pause_reasons = dict(
                    conn.execute("""
                    SELECT j.value,count(*) FROM monitor_signal AS s,
                    json_each(s.body, '$.reason') AS j
                    WHERE s.kind='暂停生成策略' AND j.type='text' GROUP BY j.value
                """)
                )
                risk_levels = {
                    str(level) + ":" + reason: count
                    for level, reason, count in conn.execute(
                        "SELECT level,code,count(*) FROM monitor_risk GROUP BY level,code"
                    )
                }
                gaps = conn.execute("SELECT count(*) FROM disputed").fetchone()[0]
            log(
                "minute",
                i=i,
                session=feed["session"],
                acks=feed["subscriptions"],
                market=feed["stats"],
                quality=feed["state"],
                pending=feed["pending"],
                disputes=gaps,
                closed=stats["market"]["closed"],
                lag=stats["market"]["latency"],
                metrics=stats["metrics"],
                cycles=counters.get("cycles", 0),
                assessments=counters.get("assessments", 0),
                blocked=counters.get("blocked", 0),
                duplicates=counters.get("signal_duplicates", 0),
                duplicate_messages=dup,
                exceptions=counters.get("exceptions", 0),
                failures={k: v for k, v in counters.items() if k.endswith("_errors")},
                jobs=counts,
                signals=signals,
                task_quality=pauses,
                pause_reasons=pause_reasons,
                risk_levels=risk_levels,
                watch={
                    key: counters.get("watch_" + key, 0)
                    for key in (
                        "samples",
                        "future_quotes",
                        "new_live_quotes",
                        "new_live_quote_stale",
                        "clock_regressions",
                    )
                },
                rss_kib=int(Path("/proc/self/statm").read_text().split()[1])
                * os.sysconf("SC_PAGE_SIZE")
                // 1024,
                db_bytes=Path(os.environ["BTC_DB"]).stat().st_size,
            )
            assert not counters.get("watch_new_live_quote_stale", 0)
            assert not dup and c.generation == gen and len(c.acks) == 9 and c.state == "connected"
            assert now() - s.last_watch < 10000 and s.thread.is_alive() and s.worker.is_alive()
            return feed["stats"], counters["cycles"]

        def job(i, minutes):
            return api(
                "backtests",
                dict(
                    start=end - minutes * 60000,
                    end=end,
                    seed=i,
                    profile=profile(),
                    cadence="5m",
                    research=minutes == 720,
                ),
            )["id"]

        start = time.monotonic()
        previous, cycles = sample(0)
        for i in range(1, 121):
            if i % 5 == 1:
                first = job(i, 720)
                second = job(i, 180)
                cancel = job(i, 240)
                api("backtests/" + cancel + "/cancel", {})
                missing = job(i, 730 * 1440)
            time.sleep(max(0, start + i * 60 + 1 - time.monotonic()))
            stats, completed = sample(i)
            assert all(stats[k] > previous[k] for k in ("trades", "heartbeat", *STEPS))
            assert completed > cycles
            previous, cycles = stats, completed
            if i % 5 == 0:
                states = [
                    api("backtests/" + k)["run"]["state"] for k in (first, second, cancel, missing)
                ]
                log("jobs", i=i, states=states)
                assert states == ["已完成", "已完成", "已取消", "已失败"]
                assert "预热" in api("backtests/" + missing)["run"]["error"]
        elapsed = time.monotonic() - start
        assert elapsed >= 7200 and hashes() == sha and not s.stats["exceptions"]
        with db() as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        log("continuous", seconds=elapsed, session=gen)
        ready(gen, 0)
        checks = c.stats["rechecked"]
        evaluations = s.stats["assessments"]
        drill = time.monotonic()
        log("disconnect", session=gen, checks=checks)
        c.ws.socket.shutdown(socket.SHUT_RDWR)
        for _ in range(100):
            if not c.status()["valid"]:
                break
            time.sleep(0.05)
        assert not c.status()["valid"] and not s.summary()["ready"]
        log("blocked", state=c.status()["state"])
        ready(gen + 1, evaluations)
        assert (
            c.stats["rechecked"] >= checks + 8 and not c.pending and not c.db.disputed_intervals()
        )
        log(
            "recovered",
            session=c.generation,
            checks=c.stats["rechecked"],
            seconds=time.monotonic() - drill,
        )


if __name__ == "__main__":
    main()
