"""Run or verify a 120-minute public feed soak with isolated fake AI, never billable AI."""

import argparse
import asyncio
import hashlib
import json
import math
import os
import platform
import re
import resource
import secrets
import socket
import statistics
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from check_phase5 import manifest, profile
from fastapi.testclient import TestClient
from phase7_body_oracle import normalize_body, verify_backtest_body
from phase7_metric_verify import checked_metric_event, digest, oracle_projection
from phase7_report_body import CONTRACT as BODY_CONTRACT
from phase7_report_body import body_event
from phase7_report_body import loads as load_report_json

from app.ai.report import TEMPLATE_VERSION
from app.ai.report import hashes as snapshot_hashes
from app.archive import now
from app.backtest.data import Snapshot
from app.backtest.jobs import db, source
from app.main import create_app
from app.market import STEPS
from app.strategy.config import NAMES

REQUIRED = ("trades", "heartbeat", *STEPS)
TERMINAL = {"complete", "failed", "cancelled"}
DRILLS = {"socket", "restart", "timeout", "invalid", "service", "budget"}
ORIGINAL_COMMIT = "5a73441d840ce201f08567a1c929e35daa8b8576"
FIXED_CONTRACT = "request-recovery-cohort-metrics-v3"
QUALIFIED_END = 1797465600000  # 2026-12-17 00:00 UTC, independent quality preflight
COHORT_LABELS = {
    "train": "训练段（样本内）",
    "validation": "验证段",
    "holdout": "留出段（样本外）",
}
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


HARNESS_FILES = (
    "tests/check_phase7.py",
    "tests/phase7_metric_verify.py",
    "tests/phase7_body_oracle.py",
    "tests/phase7_report_body.py",
)
ARCHIVED_V3_HARNESS = HARNESS_FILES[:2]


def hashes():
    return manifest() | {
        name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in HARNESS_FILES
    }


def archived_hashes(commit):
    """Rebind original harness files using Git, never using the log as the oracle."""
    assert re.fullmatch(r"[0-9a-f]{40}", commit), "full archived commit SHA required"
    subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], check=True)
    current = manifest()
    historical = {}
    for name in (*current, *ARCHIVED_V3_HARNESS):
        body = subprocess.check_output(["git", "show", f"{commit}:backend/{name}"])
        historical[name] = hashlib.sha256(body).hexdigest()
    assert all(historical[key] == digest for key, digest in current.items()), (
        "old long-run evidence does not match current backend runtime, migrations or inputs"
    )
    return historical


def quantiles(data):
    values = sorted(data)
    assert values
    return {
        "n": len(values),
        "p50": round(statistics.median(values), 3),
        "p95": round(values[min(len(values) - 1, (len(values) * 95 + 99) // 100 - 1)], 3),
        "max": round(values[-1], 3),
    }


def amount(trades, rate):
    assert type(trades) is int and trades >= 0
    if trades == 0:
        assert rate is None, "zero trades cannot have a win rate"
    else:
        assert type(rate) in (float, int) and math.isfinite(rate) and 0 <= rate <= 1, (
            "nonzero persisted cohort must supply an actual win rate"
        )
    return dict(trades=trades, win_rate=rate)


def sample_fields(row):
    assert "win_rate" in row, "persisted result is missing the cohort win_rate field"
    start, end = row["start"], row["end"]
    assert type(start) is type(end) is int and 0 < start < end
    return dict(start=start, end=end, **amount(row["trades"], row["win_rate"]))


def checked_storage(row):
    value = sample_fields(row)
    count, wins = value["trades"], row["wins"]
    assert type(wins) is int and 0 <= wins <= count
    assert value["win_rate"] == (wins / count if count else None)
    return value


def rolling_fields(row):
    windows = row["windows"]
    assert type(windows) is int and windows >= 0
    value = amount(row["trades"], row["win_rate"])
    assert windows or value["trades"] == 0
    return dict(windows=windows, **value)


def stored_cohorts(run_id):
    with db() as conn:
        persisted = conn.execute(
            "SELECT state,report FROM backtest_run WHERE id=?", (run_id,)
        ).fetchone()
    assert persisted and persisted[0] == "已完成" and persisted[1]
    raw = json.loads(persisted[1])
    validation = raw["validation"]
    table = validation["table"]
    out = {name: checked_storage(table[name]) for name in COHORT_LABELS}
    full = checked_storage(raw["config"] | raw["metrics"])
    walk = validation["walk"]
    for w in walk:
        checked_storage(w)
    total = sum(w["trades"] for w in walk)
    wins = sum(w["wins"] for w in walk)
    assert (total, wins) == (validation["walk_trades"], validation["walk_wins"])
    assert validation["walk_win_rate"] == (wins / total if total else None)
    rolling = rolling_fields(
        dict(
            windows=len(walk),
            trades=total,
            win_rate=validation["walk_win_rate"],
        )
    )
    return dict(full=full, **out, rolling=rolling)


def metric_event(run_id, local, mock, cohorts=None):
    with db() as conn:
        persisted = conn.execute(
            "SELECT state,report,checksum FROM backtest_run WHERE id=?", (run_id,)
        ).fetchone()
        frozen = conn.execute(
            "SELECT body FROM ai_snapshot WHERE id=?", (local["snapshot_id"],)
        ).fetchone()
    assert persisted and persisted[0] == "已完成" and persisted[1] and frozen
    source = oracle_projection(json.loads(persisted[1]))
    frozen_body = json.loads(frozen[0])
    assert frozen_body.pop("snapshot_id") == local["snapshot_id"]
    assert snapshot_hashes(frozen_body) == local["snapshot_id"], "corrupted frozen snapshot"
    assert frozen_body["backtest"]["checksum"] == persisted[2], (
        "report snapshot does not reference the same persisted run"
    )

    def text(report):
        snippets = [x["text"] for x in report["sections"] if x["id"] == "backtest"]
        assert len(snippets) == 1
        return snippets[0]

    event = dict(
        metrics_contract="closed-backtest-metrics-v3",
        metric_source=source,
        metric_source_sha256=digest(source),
        persisted_report_sha256=hashlib.sha256(persisted[1].encode()).hexdigest(),
        backtest_checksum=persisted[2],
        snapshot_id=local["snapshot_id"],
        metric_local_snapshot_id=local["snapshot_id"],
        metric_mock_snapshot_id=mock["snapshot_id"],
        metric_snapshot_projection=frozen_body["backtest"]["numeric_metrics"],
        metric_schema_versions=[t["schema_version"] for t in (local, mock)],
        metric_template_version=TEMPLATE_VERSION,
        metric_prompt_versions=[t["prompt_version"] for t in (local, mock)],
        metric_local_text=text(local),
        metric_mock_text=text(mock),
    )
    checked_metric_event(event)
    if cohorts is not None:
        with db() as conn:
            event.update(body_event(conn, local, mock))
        for kind in ("local", "mock"):
            verify_backtest_body(event[f"metric_{kind}_text"], source, cohorts, kind)
    return event


def reported_cohorts(report):
    sections = [x["text"] for x in report["sections"] if x["id"] == "backtest"]
    assert len(sections) == 1
    lines = sections[0].split("。")
    # Parse the production display's independent scopes; scanning for labels or
    # merely comparing Local and Mock strings would miss a shared adapter error.
    number = r"不可用|[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?\d+)?"

    percent = r"(?:（([0-9]+(?:\.[0-9]+)?)%）)?"

    def checked_percent(ratio, shown):
        if ratio == "不可用":
            assert shown is None
        else:
            assert shown is not None, "published cohort should display the percentage too"
            want = (Decimal(ratio) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            assert Decimal(shown) == want

    def unique(pattern, tail=False):
        matches = [re.match(pattern, x) if tail else re.fullmatch(pattern, x) for x in lines]
        matches = [m for m in matches if m]
        assert len(matches) == 1, "report has a missing or duplicated cohort"
        return matches[0].groups()

    def payload(start, end, count, rate, shown=None, *, needs_percent=False):
        if needs_percent:
            checked_percent(rate, shown)
        return sample_fields(
            dict(
                start=int(start),
                end=int(end),
                trades=int(count),
                win_rate=None if rate == "不可用" else float(rate),
            )
        )

    span = r"（UTC 毫秒）(\d+)–(\d+)；模拟交易 (\d+)；"
    start, end, count = unique("全区间" + span, tail=True)
    (rate,) = unique(f"全区间历史胜率（比例）({number})；不代表未来盈利概率")
    out = {"full": payload(start, end, count, rate)}
    for key, label in COHORT_LABELS.items():
        out[key] = payload(
            *unique(
                re.escape(label)
                + span
                + rf"收益率（比例）[^；]+；最大回撤（比例）[^；]+；胜率（比例）({number}){percent}"
            ),
            needs_percent=True,
        )
    assert "样本内历史胜率" not in sections[0]
    if "滚动测试：未提供可核验窗口数据" in lines:
        unique(r"滚动测试：未提供可核验窗口数据")
        out["rolling"] = rolling_fields(dict(windows=0, trades=0, win_rate=None))
    else:
        windows, trades, rate, shown = unique(
            rf"滚动测试窗口 (\d+)；窗口累计模拟交易 (\d+)；窗口平均收益率（比例）[^；]+；"
            rf"仅合并各测试窗口交易，不等同全区间结果；滚动测试窗口已平仓交易胜率（比例）({number}){percent}"
        )
        checked_percent(rate, shown)
        out["rolling"] = rolling_fields(
            dict(
                windows=int(windows),
                trades=int(trades),
                win_rate=None if rate == "不可用" else float(rate),
            )
        )

    return out


def verified_replay_reports(rows):
    checks = [r for r in rows if r["event"] == "replay_report"]
    assert [r["i"] for r in checks] == list(range(5, 121, 5))
    nonzero = Counter()
    for row in checks:
        assert row["mock_provider"] == "mock"
        expected = row["persisted"]
        assert expected.keys() == {"full", *COHORT_LABELS, "rolling"}
        for key, sample in expected.items():
            fields = rolling_fields if key == "rolling" else sample_fields
            assert sample == fields(sample)
            for view in ("local", "mock"):
                actual = row[view][key]
                assert fields(actual) == sample
                assert actual == sample
            nonzero[key] += int(sample["trades"] > 0)
    return checks, dict(nonzero)


def verify_body_proof(row):
    """Bind the public backtest excerpt to the separately verified live envelope."""
    assert row["report_body_contract"] == BODY_CONTRACT
    for provider in ("local", "mock"):
        proof = row[f"report_body_{provider}"]
        assert proof.keys() == {
            "report_id",
            "snapshot_id",
            "sections",
            "sha256",
            "backtest_section_sha256",
        }
        assert proof["snapshot_id"] == row["snapshot_id"]
        assert type(proof["sections"]) is int and proof["sections"] > 1
        assert all(re.fullmatch(r"[0-9a-f]{64}", proof[k]) for k in ("report_id", "sha256"))
        text = row[f"metric_{provider}_text"].strip(" \t\r\n")
        assert proof["backtest_section_sha256"] == hashlib.sha256(text.encode()).hexdigest()


def verify(path, expected_commit, continuous_only=False, *, archived=False):
    """Ensure this evidence was produced against this exact checkout, not an old run."""
    raw = Path(path).read_bytes()
    rows = [load_report_json(line.decode("utf-8")) for line in raw.splitlines()]
    assert rows and rows[0]["event"] == "boot"
    assert not (archived and continuous_only)
    expected_hashes = archived_hashes(expected_commit) if archived else hashes()
    if continuous_only:
        # The old evidence stays bound to the old source manifest. Never make a
        # runtime hash mismatch disappear by borrowing an old manifest hash.
        assert expected_commit == ORIGINAL_COMMIT
        expected_hashes["tests/check_phase7.py"] = ORIGINAL_HARNESS
        for name in HARNESS_FILES[1:]:
            expected_hashes.pop(name, None)
    else:
        assert rows[-1]["event"] == "passed"
        assert rows[0].get("contract") == FIXED_CONTRACT, (
            "old long-run evidence does not satisfy metric-v3; use its pinned verifier"
        )
        assert rows[0].get("history_end") == QUALIFIED_END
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
    if not continuous_only:
        assert drills["restart"]["fresh_process"] and drills["restart"]["request_recovered"]
        research_reports, nonzero_cohorts = verified_replay_reports(rows)
        checked_metrics = 0
        for row in research_reports:
            if "tests/phase7_report_body.py" in expected_hashes:
                verify_body_proof(row)
            for kind in ("local", "mock"):
                key = f"metric_{kind}_text"
                row[key] = normalize_body(row[key])
            checked_metrics += checked_metric_event(row)
            for kind in ("local", "mock"):
                verify_backtest_body(
                    row[f"metric_{kind}_text"], row["metric_source"], row["persisted"], kind
                )
    probes = [r for r in rows if r["event"] == "report_probe"]
    assert sum(r["mode"] == "local" for r in probes) == 60
    assert sum(r["mode"] == "mock" for r in probes) == 60
    mocks = [r for r in probes if r["mode"] == "mock" and r["provider"] == "mock"]
    assert mocks and all(r["deduplicated"] for r in probes if r["mode"] == "mock")
    assert len({r["i"] for r in probes}) == 120
    if not continuous_only:
        assert all(
            r["request_recovered"] and r["report_parity"] for r in probes if r["mode"] == "mock"
        )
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
    if not continuous_only:
        result["replay_report_probes"] = len(research_reports)
        result["replay_numeric_metrics_per_provider"] = checked_metrics
        result["replay_cohort_checks_per_provider"] = len(research_reports) * (
            len(COHORT_LABELS) + 1
        )
        result["replay_cohort_nonzero_batches"] = nonzero_cohorts
        result["request_recoveries"] = sum(r.get("request_recovered", False) for r in probes)
        result["report_parity_checks"] = sum(r.get("report_parity", False) for r in probes)
        assert result["request_recoveries"] == result["report_parity_checks"] == 60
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


def api(client, route, body=None):
    r = client.request("POST" if body is not None else "GET", "/api/v1/" + route, json=body)
    if r.status_code != 200:
        raise RuntimeError(f"{route.split('/')[0]} status {r.status_code}")
    return r.json()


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


def restart_probe():
    """Internal child-process drill only; secrets are piped in, not logged or passed in argv."""
    if not __debug__ or not os.getenv("BTC_DB") or os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("dedicated fixture database and no model key required")
    p = json.load(sys.stdin)
    assert all(re.fullmatch("[0-9a-f]{64}", p[k]) for k in ("token", "request", "report", "job"))
    app = create_app()
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + p["token"]
        report = api(client, "ai/reports/" + p["report"])["report"]
        assert report["report_id"] == p["report"] and report["provider"] == "local"
        traced = api(client, "ai/jobs/by-request/" + p["request"])["job"]
        assert traced["id"] == p["job"] and traced["state"] == "complete"
        assert traced["report_id"] == p["report"]
        ready(app, 1, 0)
        usage = api(client, "ai/status")["usage"]
        assert usage["real"] == 0
    print(json.dumps({"pid": os.getpid(), "real": usage["real"], "simulated": usage["simulated"]}))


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
        assert end == QUALIFIED_END, "use the qualified 2026-12-17 UTC cutoff"
        archive.check(end - 86_400_000, end)
    token = secrets.token_hex(32)
    os.environ["BTC_PRIVATE_OWNER_SHA256"] = hashlib.sha256(token.encode()).hexdigest()
    version_hashes = hashes()
    log(
        "boot",
        commit=commit,
        sha=version_hashes,
        history=history,
        history_end=end,
        python=platform.python_version(),
        system=platform.platform(),
        market="BingX public BTC-USDT",
        ai="mock-only",
        scope="drills_only" if drills_only else "full_run",
        contract=FIXED_CONTRACT,
    )

    def local(client):
        start = time.monotonic()
        report = api(client, "ai/local")["report"]
        assert report["provider"] == "local" and report["sections"]
        assert report["snapshot_id"] and report["report_id"]
        assert report["generated_at"] <= now() + 5000
        rules = [x for x in report["sections"] if x["id"].startswith("strategy:")]
        assert [x["title"] for x in rules] == list(NAMES)
        assert all(" · " in x["text"] for x in rules)  # every named rule has an explicit outcome
        return report, (time.monotonic() - start) * 1000

    def run_mock(client, report, parallel):
        start = time.monotonic()
        request_id = secrets.token_hex(32)
        recovery = "ai/jobs/by-request/" + request_id
        assert api(client, recovery)["job"] is None

        def enqueue():
            return api(
                client,
                "ai/reports",
                {"snapshot_id": report["snapshot_id"], "request_id": request_id},
            )["job"]

        if parallel:
            with ThreadPoolExecutor(max_workers=3) as workers:
                requests = list(workers.map(lambda i: enqueue(), range(3)))
        else:
            requests = [enqueue()]
        job = requests[0]
        unique_job = len({r["id"] for r in requests}) == 1
        assert unique_job
        # Like Android after a lost POST response: recover identity by request ID,
        # not by resending POST. Direct and recovered views must converge.
        recovered = api(client, recovery)["job"]
        assert recovered["id"] == job["id"]
        job = recovered
        until = time.monotonic() + 20
        while job["state"] not in TERMINAL and time.monotonic() < until:
            time.sleep(0.3)
            job = api(client, recovery)["job"]
        assert job["state"] == "complete" and job["report_id"]
        assert api(client, "ai/jobs/" + job["id"])["job"] == job
        detail = "ai/reports/" + job["report_id"]
        output = api(client, detail)["report"]
        current = api(client, detail + "?current=true")["report"]
        assert (
            output["snapshot_id"] == report["snapshot_id"]
            and current["report_id"] == output["report_id"]
        )
        assert output["provider"] in ("local", "mock")
        assert current["sections"] == output["sections"]
        # Only ordering may differ. All display facts and risk text belong to the
        # same immutable local snapshot, never to a model-written phrase.
        facts = {x["id"]: (x["title"], x["text"]) for x in output["sections"]}
        truth = {x["id"]: (x["title"], x["text"]) for x in report["sections"]}
        assert len(output["sections"]) == len(report["sections"]) == len(facts) == len(truth)
        assert facts == truth
        elapsed = (time.monotonic() - start) * 1000
        repeated = enqueue()
        assert repeated["id"] == job["id"]
        return output, elapsed, unique_job, repeated["state"] == "complete", request_id, job["id"]

    app = create_app()
    mock = MockAIProvider()
    app.state.ai_mock_limit = 200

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
                    result, ai_ms, unique, cached, _, _ = run_mock(client, old, i % 5 == 1)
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
                        request_recovered=True,
                        report_parity=True,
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
                    stored = stored_cohorts(first)
                    app.state.ai_provider = mock
                    for attempt in range(3):
                        research = api(client, "ai/local?backtest_id=" + first)["report"]
                        local_fields = reported_cohorts(research)
                        assert local_fields == stored
                        evaluated, *_ = run_mock(client, research, False)
                        if evaluated["provider"] == "mock":
                            break
                        assert evaluated["fallback_reason"] == "snapshot_expired"
                        time.sleep(attempt + 0.1)
                    assert evaluated["provider"] == "mock", "no verified Mock cohort report"
                    mock_fields = reported_cohorts(evaluated)
                    assert mock_fields == stored
                    log(
                        "replay_report",
                        i=i,
                        mock_provider=evaluated["provider"],
                        persisted=stored,
                        local=local_fields,
                        mock=mock_fields,
                        **metric_event(first, research, evaluated, stored),
                    )
                    app.state.ai_provider = mock if mode == "mock" else None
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
                output, duration, _, _, request_id, job_id = run_mock(client, local_report, False)
                if output.get("fallback_reason") != "snapshot_expired":
                    assert (
                        output["provider"] == "local" and output.get("fallback_reason") == expected
                    )
                    return output, duration, retry, request_id, job_id
            raise TimeoutError("could not acquire a coherent snapshot for controlled analysis")

        os.environ["AI_TIMEOUT_SECONDS"] = "2"
        for kind, failure, expected in [
            ("timeout", "timeout", "timeout"),
            ("invalid", "invalid", "invalid_output"),
            ("service", "provider_unavailable", "provider_unavailable"),
        ]:
            fault = Fault(failure)
            app.state.ai_provider = fault
            _, elapsed_ms, reacquired, _, _ = controlled_analysis(expected)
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
        saved, elapsed_ms, reacquired, saved_request, saved_job = controlled_analysis(
            "budget_exhausted"
        )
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
    child = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--restart-probe"],
        input=json.dumps(
            dict(token=token, request=saved_request, report=saved["report_id"], job=saved_job)
        ),
        capture_output=True,
        text=True,
        check=True,
        timeout=450,
    )
    final_usage = json.loads(child.stdout.splitlines()[-1])
    assert final_usage["pid"] != os.getpid() and final_usage["real"] == 0
    log(
        "controlled",
        kind="restart",
        passed=True,
        seconds=round(time.monotonic() - stamp, 3),
        fresh_process=True,
        request_recovered=True,
    )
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
    modes.add_argument("--verify-archived", nargs=2, metavar=("JSONL", "ORIGINAL_COMMIT"))
    modes.add_argument("--verify-continuous", metavar="ORIGINAL_JSONL")
    modes.add_argument("--verify-drills", nargs=2, metavar=("JSONL", "COMMIT"))
    modes.add_argument("--drills-only", action="store_true")
    modes.add_argument("--restart-probe", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.verify:
        verify(*args.verify)
    elif args.verify_archived:
        verify(*args.verify_archived, archived=True)
    elif args.verify_continuous:
        verify(args.verify_continuous, ORIGINAL_COMMIT, continuous_only=True)
    elif args.verify_drills:
        verify_drill_file(*args.verify_drills)
    elif args.restart_probe:
        restart_probe()
    else:
        live(drills_only=args.drills_only)
