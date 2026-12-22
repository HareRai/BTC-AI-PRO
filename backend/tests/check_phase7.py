"""Run or verify a 120-minute public feed soak with isolated fake AI, never billable AI."""

import argparse
import asyncio
import hashlib
import json
import os
import platform
import re
import resource
import secrets
import socket
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from check_phase5 import manifest, profile
from fastapi.testclient import TestClient

from app.archive import now
from app.backtest.data import Snapshot
from app.backtest.jobs import db, source
from app.main import create_app
from app.market import STEPS

REQUIRED = ("trades", "heartbeat", *STEPS)
TERMINAL = {"complete", "failed", "cancelled"}
DRILLS = {"socket", "restart", "timeout", "invalid", "service", "budget"}
ORIGINAL_COMMIT = "5a73441d840ce201f08567a1c929e35daa8b8576"
ORIGINAL_HARNESS = "cfffaa2d4095901363685f1a2cea24c09b2919cca0eb5df7136f23b4b7fbb2a0"


def log(event, **fields):
    print(
        json.dumps(
            dict(utc=now(), event=event, **fields), ensure_ascii=False, separators=(",", ":")
        ),
        flush=True,
    )


def verified_drills(rows):
    records = [r for r in rows if r["event"] == "controlled"]
    assert len(records) == len(DRILLS)
    drills = {r["kind"]: r for r in records}
    assert set(drills) == DRILLS
    assert all(r["passed"] is True for r in drills.values())
    assert drills["socket"]["session"] >= 2 and drills["socket"]["repaired_windows"] >= 8
    assert drills["socket"]["seconds"] >= 0 and drills["restart"]["seconds"] >= 0
    for key, reason in {
        "timeout": "timeout",
        "invalid": "invalid_output",
        "service": "provider_unavailable",
        "budget": "budget_exhausted",
    }.items():
        assert drills[key]["fallback"] == reason
    return drills


def hashes():
    return manifest() | {
        "tests/check_phase7.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    }


def quantiles(data):
    values = sorted(data)
    assert values
    return {
        "n": len(values),
        "p50": round(statistics.median(values), 3),
        "p95": round(values[min(len(values) - 1, (len(values) * 95 + 99) // 100 - 1)], 3),
        "max": round(values[-1], 3),
    }


def verify(path, expected_commit, continuous_only=False):
    """Ensure this evidence was produced against this exact checkout, not an old run."""
    raw = Path(path).read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows and rows[0]["event"] == "boot"
    expected_hashes = hashes()
    if continuous_only:
        assert expected_commit == ORIGINAL_COMMIT
        expected_hashes["tests/check_phase7.py"] = ORIGINAL_HARNESS
    else:
        assert rows[-1]["event"] == "passed"
    assert rows[0]["commit"] == expected_commit and rows[0]["sha"] == expected_hashes
    assert rows[0]["market"] == "BingX public BTC-USDT" and rows[0]["ai"] == "mock-only"
    assert all(a["utc"] <= b["utc"] for a, b in zip(rows, rows[1:]))
    samples = [row for row in rows if row["event"] == "minute"]
    assert [s["i"] for s in samples] == list(range(121))
    first, last = samples[0], samples[-1]
    continuous = [r for r in rows if r["event"] == "continuous"]
    assert len(continuous) == 1 and continuous[0]["seconds"] >= 7200
    assert last["utc"] - first["utc"] >= 7_200_000
    for s in samples:
        assert s["session"] == first["session"] and s["acks"] == 9
        assert s["real"] == 0 and s["duplicate_messages"] == s["monitor_exceptions"] == 0
        assert all(not n for n in s["monitor_errors"].values())
        assert s["monitor"]["failed"] == 0
    for a, b in zip(samples, samples[1:]):
        assert 50_000 <= b["utc"] - a["utc"] <= 70_000
        assert b["cycles"] > a["cycles"]
        assert all(b["market"][k] > a["market"][k] for k in REQUIRED)
    assert last["market"].get("disconnects", 0) == first["market"].get("disconnects", 0)
    jobs = [r for r in rows if r["event"] == "isolated_jobs"]
    assert len(jobs) == 24 and all(
        r["states"] == ["已完成", "已完成", "已取消", "已失败"] and r["expected_prewarm"]
        for r in jobs
    )
    drills = {} if continuous_only else verified_drills(rows)
    probes = [r for r in rows if r["event"] == "report_probe"]
    assert sum(r["mode"] == "local" for r in probes) == 60
    assert sum(r["mode"] == "mock" for r in probes) == 60
    mocks = [r for r in probes if r["mode"] == "mock" and r["provider"] == "mock"]
    assert mocks and all(r["deduplicated"] for r in probes if r["mode"] == "mock")
    assert len({r["i"] for r in probes}) == 120
    assert all(r.get("cached") for r in mocks)
    assert all(r["provider"] == "local" for r in probes if r["mode"] == "local")
    latencies = {
        "local_fetch_ms": quantiles([r["local_ms"] for r in probes]),
        "mock_e2e_ms": quantiles([r["ai_ms"] for r in mocks]),
        "monitor_api_ms_by_mode": {
            mode: quantiles([r["monitor_ms"] for r in samples[1:] if r["mode"] == mode])
            for mode in ("local", "mock")
        },
    }
    work = {}
    for mode in ("local", "mock"):
        deltas = [(a, b) for a, b in zip(samples, samples[1:]) if b["mode"] == mode]
        work[mode] = {
            "minute_samples": len(deltas),
            "trades": sum(b["market"]["trades"] - a["market"]["trades"] for a, b in deltas),
            "cycles": sum(b["cycles"] - a["cycles"] for a, b in deltas),
            "cpu_s": round(sum(b["cpu_s"] - a["cpu_s"] for a, b in deltas), 3),
            "rest_requests": sum(
                b["market"].get("requests", 0) - a["market"].get("requests", 0) for a, b in deltas
            ),
        }
    result = {
        "commit": expected_commit,
        "source": rows[0]["market"],
        "ai": "mock-only",
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "start": first["utc"],
        "end": last["utc"],
        "seconds": continuous[0]["seconds"],
        "minutes": len(samples) - 1,
        "market_delta": {
            k: last["market"].get(k, 0) - first["market"].get(k, 0) for k in last["market"]
        },
        "monitor_delta": {
            k: last["monitor"][k] - first["monitor"][k]
            for k in ("runs", "success", "failed", "monitor_signal", "strategy_ticket")
        },
        "task_statuses": last["jobs"],
        "assessment_delta": last["assessments"] - first["assessments"],
        "quality_samples": dict(Counter(s["quality"] for s in samples)),
        "quality_pending_samples": sum(bool(s["pending"]) for s in samples),
        "max_disputed": max(s["disputes"] for s in samples),
        "duplicate_messages": max(s["duplicate_messages"] for s in samples),
        "inbox_delta": last["inbox"] - first["inbox"],
        "report_probe_outcomes": dict(Counter(r["provider"] for r in probes)),
        "report_fallbacks": dict(Counter(r["reason"] for r in probes if r["reason"])),
        "mock_jobs": sum(r["mode"] == "mock" for r in probes),
        "mock_successes": len(mocks),
        "cache_checks": sum(r.get("cached", False) for r in probes),
        "cache_reuse_rate": sum(r.get("cached", False) for r in probes) / 60,
        "mock_fallback_rate": (60 - len(mocks)) / 60,
        "duplicate_jobs": sum(not r.get("deduplicated", True) for r in probes),
        "mock_usage": (last if continuous_only else rows[-1])["simulated"],
        "real_usage": (last if continuous_only else rows[-1])["real"],
        "scope": "continuous_segment_only" if continuous_only else "full_run",
        "latencies": latencies,
        "core_workload_by_mode": work,
        "peak_rss_kib": max(s["rss_kib"] for s in samples),
        "database_bytes_start": first["db_bytes"],
        "database_bytes_end": last["db_bytes"],
        "wal_bytes_end": last["wal_bytes"],
        "controlled_drills": drills,
        "limits": [
            "No real model calls or production server.",
            "Paired clock intervals measure observed workload; different live market intensity "
            "and historical-job timing are confounders.",
            "No physical Android install or background-device notification evidence.",
        ],
    }
    assert result["real_usage"] == 0 and result["duplicate_jobs"] == 0
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


def verify_drill_file(path, commit):
    raw = Path(path).read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows[0]["event"] == "boot" and rows[-1]["event"] == "passed"
    assert rows[0]["commit"] == commit and rows[0]["sha"] == hashes()
    assert rows[0]["scope"] == "drills_only" and rows[0]["ai"] == "mock-only"
    assert rows[0]["market"] == "BingX public BTC-USDT"
    assert rows[0]["history"] is None and rows[-1]["replay_jobs"] == 0
    assert rows[-1]["real"] == 0
    assert not any(r["event"] in {"minute", "continuous", "isolated_jobs"} for r in rows)
    assert all(a["utc"] <= b["utc"] for a, b in zip(rows, rows[1:]))
    print(
        json.dumps(
            {
                "commit": commit,
                "scope": "drills_only",
                "ai": "mock-only",
                "source": rows[0]["market"],
                "real_usage": rows[-1]["real"],
                "replay_jobs": rows[-1]["replay_jobs"],
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
                "controlled_drills": verified_drills(rows),
            },
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )


def live(drills_only=False):
    from app.ai.provider import MockAIProvider, ProviderError

    if not __debug__ or not os.getenv("BTC_DB") or os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("fresh dedicated database and no OpenAI key required")
    with db() as conn:
        for table in (
            "market_candles",
            "strategy_ticket",
            "monitor_run",
            "monitor_config",
            "delivery",
            "backtest_run",
        ):
            assert not conn.execute("SELECT 1 FROM " + table + " LIMIT 1").fetchone()
    if drills_only:
        commit = os.getenv("BTC_GIT_SHA", "")
        if not re.fullmatch("[0-9a-f]{40}", commit):
            raise ValueError("an exact BTC_GIT_SHA is required for isolated drills")
        if os.getenv("BTC_HISTORY") or os.getenv("BTC_HISTORY_SHA256"):
            raise ValueError("isolated drills must run without historical replay input")
        history, end = None, None
    else:
        path, history, commit = source()
        archive = Snapshot(path, history)
        end = archive.end
        archive.check(end - 86_400_000, end)
    token = secrets.token_hex(32)
    os.environ["BTC_PRIVATE_OWNER_SHA256"] = hashlib.sha256(token.encode()).hexdigest()
    version_hashes = hashes()
    log(
        "boot",
        commit=commit,
        sha=version_hashes,
        history=history,
        python=platform.python_version(),
        system=platform.platform(),
        market="BingX public BTC-USDT",
        ai="mock-only",
        scope="drills_only" if drills_only else "full_run",
    )

    def api(client, route, body=None):
        r = client.request("POST" if body is not None else "GET", "/api/v1/" + route, json=body)
        if r.status_code != 200:
            raise RuntimeError(f"{route.split('/')[0]} status {r.status_code}")
        return r.json()

    def local(client):
        start = time.monotonic()
        report = api(client, "ai/local")["report"]
        assert report["provider"] == "local" and report["sections"]
        assert report["snapshot_id"] and report["report_id"]
        assert report["generated_at"] <= now() + 5000
        return report, (time.monotonic() - start) * 1000

    def run_mock(client, report, parallel):
        start = time.monotonic()

        def enqueue():
            return api(
                client,
                "ai/reports",
                {"snapshot_id": report["snapshot_id"]},
            )["job"]

        if parallel:
            with ThreadPoolExecutor(max_workers=3) as workers:
                requests = list(workers.map(lambda i: enqueue(), range(3)))
        else:
            requests = [enqueue()]
        job = requests[0]
        unique_job = len({r["id"] for r in requests}) == 1
        assert unique_job
        until = time.monotonic() + 20
        while job["state"] not in TERMINAL and time.monotonic() < until:
            time.sleep(0.3)
            job = api(client, "ai/jobs/" + job["id"])["job"]
        assert job["state"] == "complete" and job["report_id"]
        output = api(client, "ai/reports/" + job["report_id"])["report"]
        assert output["snapshot_id"] == report["snapshot_id"]
        assert output["provider"] in ("local", "mock")
        assert len(output["sections"]) == len(report["sections"])
        elapsed = (time.monotonic() - start) * 1000
        repeated = enqueue()
        assert repeated["id"] == job["id"]
        return output, elapsed, unique_job, repeated["state"] == "complete"

    def ready(app, session, assessments):
        c, s = app.state.collector, app.state.strategies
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
                )
            time.sleep(1)
        raise TimeoutError("eight confirmed windows not ready")

    app = create_app()
    mock = MockAIProvider()
    app.state.ai_mock_limit = 100

    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + token
        c, s = app.state.collector, app.state.strategies
        api(client, "strategies/profile", profile())
        ready(app, 1, 0)
        gen = c.generation

        def sample(i, mode):
            stamp = time.monotonic()
            details = api(client, "monitor/metrics")
            monitor_ms = (time.monotonic() - stamp) * 1000
            f, count, m = details["collector"], details["strategy"], details["metrics"]
            usage = api(client, "ai/status")["usage"]
            with db() as conn:
                duplicates = conn.execute("""
                    SELECT count(*) FROM (
                      SELECT message FROM delivery_attempt WHERE state='server_sent'
                      GROUP BY message HAVING count(*)>1)
                """).fetchone()[0]
                inbox = conn.execute(
                    "SELECT count(*) FROM delivery WHERE state='server_sent'"
                ).fetchone()[0]
                jobs = dict(conn.execute("SELECT state,count(*) FROM backtest_run GROUP BY state"))
                disputes = conn.execute("SELECT count(*) FROM disputed").fetchone()[0]
            db_path = Path(os.environ["BTC_DB"])
            wal_path = db_path.with_name(db_path.name + "-wal")
            log(
                "minute",
                i=i,
                mode=mode,
                session=f["session"],
                acks=f["subscriptions"],
                market=f["stats"],
                quality=f["state"],
                pending=f["pending"],
                monitor=m,
                monitor_errors={k: v for k, v in count.items() if k.endswith("_errors")},
                monitor_exceptions=count.get("exceptions", 0),
                monitor_ms=round(monitor_ms, 3),
                cycles=count.get("cycles", 0),
                assessments=count.get("assessments", 0),
                duplicate_messages=duplicates,
                disputes=disputes,
                inbox=inbox,
                jobs=jobs,
                real=usage["real"],
                simulated=usage["simulated"],
                cpu_s=time.process_time(),
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                db_bytes=db_path.stat().st_size,
                wal_bytes=wal_path.stat().st_size if wal_path.exists() else 0,
            )
            assert not duplicates and c.generation == gen and len(c.acks) == 9
            assert c.state == "connected" and usage["real"] == 0
            assert now() - s.last_watch < 10000 and s.thread.is_alive() and s.worker.is_alive()
            return f["stats"], count["cycles"]

        def history_job(i, minutes):
            assert end is not None
            return api(
                client,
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

        if not drills_only:
            start = time.monotonic()
            previous, cycles = sample(0, "local")
            for i in range(1, 121):
                # Local/Mock/Mock/Local: balanced hour totals, no model-linked market polling.
                mode = "mock" if 31 <= i <= 90 else "local"
                app.state.ai_provider = mock if mode == "mock" else None
                if i % 5 == 1:
                    first = history_job(i, 720)
                    second = history_job(i, 180)
                    cancel = history_job(i, 240)
                    api(client, "backtests/" + cancel + "/cancel", {})
                    missing = history_job(i, 730 * 1440)
                old, local_ms = local(client)
                if mode == "mock":
                    result, ai_ms, unique, cached = run_mock(client, old, i % 5 == 1)
                    log(
                        "report_probe",
                        i=i,
                        mode=mode,
                        local_ms=round(local_ms, 3),
                        ai_ms=round(ai_ms, 3),
                        provider=result["provider"],
                        reason=result.get("fallback_reason"),
                        deduplicated=unique,
                        cached=cached,
                    )
                else:
                    log(
                        "report_probe",
                        i=i,
                        mode=mode,
                        local_ms=round(local_ms, 3),
                        provider="local",
                        reason=None,
                    )
                time.sleep(max(0, start + i * 60 + 1 - time.monotonic()))
                stats, completed = sample(i, mode)
                assert all(stats[k] > previous[k] for k in REQUIRED) and completed > cycles
                previous, cycles = stats, completed
                if i % 5 == 0:
                    experiments = [
                        api(client, "backtests/" + k)["run"]
                        for k in (first, second, cancel, missing)
                    ]
                    states = [x["state"] for x in experiments]
                    expected = "预热" in experiments[-1]["error"]
                    log("isolated_jobs", i=i, states=states, expected_prewarm=expected)
                    assert states == ["已完成", "已完成", "已取消", "已失败"] and expected
            elapsed = time.monotonic() - start
            assert elapsed >= 7200 and hashes() == version_hashes
            with db() as conn:
                assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                assert not conn.execute("PRAGMA foreign_key_check").fetchall()
            log("continuous", seconds=elapsed, session=gen)

        before = s.stats["assessments"]
        checked = c.stats["rechecked"]
        drill = time.monotonic()
        c.ws.socket.shutdown(socket.SHUT_RDWR)
        for _ in range(100):
            if not c.status()["valid"]:
                break
            time.sleep(0.05)
        assert not c.status()["valid"] and not s.summary()["ready"]
        ready(app, gen + 1, before)
        assert c.stats["rechecked"] >= checked + 8 and not c.db.disputed_intervals()
        log(
            "controlled",
            kind="socket",
            passed=True,
            seconds=round(time.monotonic() - drill, 3),
            session=c.generation,
            repaired_windows=c.stats["rechecked"] - checked,
        )

        class Fault(MockAIProvider):
            calls = 0
            model = getattr(mock, "model", "mock")

            def __init__(self, reason):
                self.reason = reason

            async def explain(self, snapshot_id, evidence):
                self.calls += 1
                if self.reason == "timeout":
                    await asyncio.sleep(20)  # the actual AI job runner should enforce its deadline
                if self.reason == "invalid":
                    from dataclasses import replace

                    source = await mock.explain(snapshot_id, evidence)
                    return replace(source, order=["absent-evidence"])
                raise ProviderError(self.reason)

        def controlled_analysis(expected):
            for retry in range(12):
                # A newly published strategy/risk can legitimately invalidate a test snapshot.
                # Keep a record of that outcome and take a new sample, without weakening the guard.
                time.sleep(2)
                local_report, _ = local(client)
                output, duration, _, _ = run_mock(client, local_report, False)
                if output.get("fallback_reason") != "snapshot_expired":
                    assert (
                        output["provider"] == "local" and output.get("fallback_reason") == expected
                    )
                    return local_report, duration, retry
            raise TimeoutError("could not acquire a coherent snapshot for controlled analysis")

        os.environ["AI_TIMEOUT_SECONDS"] = "2"
        for kind, failure, expected in [
            ("timeout", "timeout", "timeout"),
            ("invalid", "invalid", "invalid_output"),
            ("service", "provider_unavailable", "provider_unavailable"),
        ]:
            fault = Fault(failure)
            app.state.ai_provider = fault
            _, elapsed_ms, reacquired = controlled_analysis(expected)
            assert 1 <= fault.calls <= reacquired + 1
            log(
                "controlled",
                kind=kind,
                passed=True,
                fallback=expected,
                elapsed_ms=round(elapsed_ms, 3),
                reacquired_snapshots=reacquired,
            )

        app.state.ai_provider = mock
        app.state.ai_mock_limit = 0
        saved, elapsed_ms, reacquired = controlled_analysis("budget_exhausted")
        log(
            "controlled",
            kind="budget",
            passed=True,
            fallback="budget_exhausted",
            elapsed_ms=round(elapsed_ms, 3),
            reacquired_snapshots=reacquired,
        )
        assert api(client, "ai/status")["usage"]["real"] == 0

    stamp = time.monotonic()
    restarted = create_app()
    with TestClient(restarted) as client:
        client.headers["Authorization"] = "Bearer " + token
        valid = api(client, "ai/reports/" + saved["report_id"])["report"]
        assert valid["report_id"] == saved["report_id"]
        ready(restarted, 1, 0)
        final_usage = api(client, "ai/status")["usage"]
        assert final_usage["real"] == 0
        log("controlled", kind="restart", passed=True, seconds=round(time.monotonic() - stamp, 3))
    fields = {"real": final_usage["real"], "simulated": final_usage["simulated"]}
    if drills_only:
        with db() as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
            fields["replay_jobs"] = conn.execute("SELECT count(*) FROM backtest_run").fetchone()[0]
        assert fields["replay_jobs"] == 0
    log("passed", **fields)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--verify", nargs=2, metavar=("JSONL", "COMMIT"))
    modes.add_argument("--verify-continuous", metavar="ORIGINAL_JSONL")
    modes.add_argument("--verify-drills", nargs=2, metavar=("JSONL", "COMMIT"))
    modes.add_argument("--drills-only", action="store_true")
    args = cli.parse_args()
    if args.verify:
        verify(*args.verify)
    elif args.verify_continuous:
        verify(args.verify_continuous, ORIGINAL_COMMIT, continuous_only=True)
    elif args.verify_drills:
        verify_drill_file(*args.verify_drills)
    else:
        live(drills_only=args.drills_only)
