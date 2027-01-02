"""Separate actual natural-regression recovery probe. Not the strict long soak."""

import hashlib
import json
import os
import resource
import subprocess
import time
from pathlib import Path

from app.collector import STEPS, Collector, now
from app.storage import database
from app.strategy.config import NAMES, Profile
from app.strategy.service import Scheduler


def log(event, **fields):
    print(
        json.dumps(
            dict(utcMs=now(), event=event, **fields), ensure_ascii=False, separators=(",", ":")
        ),
        flush=True,
    )


def files():
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(
            [
                *Path("app").rglob("*.py"),
                *Path("migrations").rglob("*.py"),
                Path("tests/check_volume_recovery_online.py"),
                Path("requirements.txt"),
            ]
        )
    }


def sample(label):
    with s.lock, c.db.engine.connect() as conn:
        stats = c.stats.copy()
        # Record a coherent observation of the new witness without altering
        # the original natural-fault, quarantine, or recovery assertions.
        with c.cache_lock:
            price = c.item("price")
            quote_order = dict(
                time=c.trade_order.time,
                ambiguous=c.trade_order.ambiguous,
                conflicts=c.stats["trade_order_conflicts"],
                price_state=price["state"],
            )
            if quote_order["ambiguous"]:
                assert price["state"] == "stale"
                assert price["reason"] == "quote_order_ambiguity"
        sql = conn.exec_driver_sql
        log(
            label,
            session=c.generation,
            connection=c.state,
            acks=len(c.acks),
            live=c.status()["state"],
            pending=sorted(c.pending),
            errors=c.error.copy(),
            last_ping=c.last_ping,
            last_disconnect=c.disconnect_evidence(),
            assessed_session=s.generation,
            quote_time=price.get("time"),
            quote_order=quote_order,
            market={
                k: stats[k]
                for k in (
                    "heartbeat",
                    "trades",
                    "disconnects",
                    "invalid",
                    "rechecked",
                    "limits",
                    *STEPS,
                )
            },
            ends=s.analysis.get("timeframe_alignment"),
            assessed=s.observed,
            publication_ready=s.summary()["ready"],
            rejections=s.stats["rejected"],
            reasons=s.reasons,
            counters=dict(s.stats),
            ms=s.elapsed,
            analysis_metrics=s.engine.metrics(),
            rows={k: len(v.get("candles", [])) for k, v in s.analysis.get("frames", {}).items()},
            confirmed_hashes={
                k: v.get("data_version") for k, v in s.analysis.get("frames", {}).items()
            }
            if label in ("initial", "recovered")
            else None,
            contract_checked=s.contract["checked"] if s.contract else None,
            rssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            revisions=sql("SELECT count(*) FROM events WHERE kind='revision'").scalar(),
            disputed=sql("SELECT count(*) FROM disputed").scalar(),
            published=sql("SELECT count(*) FROM strategy_ticket").scalar(),
            events=sql("SELECT count(*) FROM strategy_event").scalar(),
        )
        return stats, s.stats["cycles"]


def ready(g, after):
    for j in range(300):
        if (
            c.generation >= g
            and c.status()["valid"]
            and s.contract
            and s.stats["assessments"] > after
            and s.generation == c.generation
        ):
            return
        if j % 30 == 0:
            sample("waiting")
        time.sleep(1)
    raise TimeoutError("waiting for eight verified windows")


if not __debug__ or not os.environ.get("BTC_DB"):
    raise RuntimeError("Use a dedicated migrated BTC_DB and enable assertions")
c = Collector(database())
with c.db.engine.connect() as conn:
    for table in ("strategy_ticket", "strategy_candidate", "market_candles", "snapshots"):
        if conn.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError("Live check requires a fresh database")
s = Scheduler(c)
# Explicit nonpersonal, offline-risk-only fixture. Does not alter signal rules.
s.configure(
    Profile(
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
        shares=(50, 30, 20),
        enabled=NAMES,
    )
)
sha = files()
log(
    "boot",
    commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    sha256=sha,
    config=s.p.version,
    risk="explicit synthetic settings only; live public data; no orders",
)
assert c.start()
s.start()
try:
    ready(1, 0)
    sample("initial")
    initial_session = c.generation
    baseline = c.stats["volume_recovered"]
    initial_assessments = s.stats["assessments"]
    family_counts = {k: s.stats[k] for k in NAMES}
    fault = None
    # No injected loss, synthetic frame, fabricated volume, or manual
    # transport shutdown. Absence of a natural fault is inconclusive.
    until = time.monotonic() + 1200
    while time.monotonic() < until:
        evidence = c.disconnect_evidence()
        if (
            evidence
            and evidence.get("session", 0) >= initial_session
            and evidence.get("category") == "forming_volume_regression"
            and evidence.get("period") == "1m"
            and evidence.get("prior_source") == "BingX WS"
        ):
            fault = evidence
            break
        time.sleep(0.25)
    if fault is None:
        log("inconclusive", reason="no natural 1m WS regression in 20 minutes")
        raise RuntimeError("natural fault not observed")
    log("natural_fault", evidence=fault)
    recovered = False
    blocked = 0
    quiet_samples = 0
    marker = None
    until = time.monotonic() + 900
    last_sample = 0.0
    while time.monotonic() < until:
        status = c.status()
        count = status["stats"].get("volume_recovered", 0)
        if status["asOf"] < fault["current_received"] + 300000:
            assert status["session"] == fault["session"], "WS dial during incident quarantine"
            assert status["connection"] != "connected" and not status["valid"]
            assert count <= baseline
            quiet_samples += 1
        if count <= baseline:
            assert not status["valid"], "incident admitted without recovery"
            if s.summary()["ready"]:
                after = c.status()
                assert after["stats"].get("volume_recovered", 0) > baseline
            blocked += 1
            if marker is None:
                rows = c.db.read("SELECT body FROM collector WHERE name=?", "volume_fence_v1")
                coordinate = ["1m", fault["candle_open"], fault["current_received"]]
                if rows and coordinate in rows[0]["incidents"]:
                    marker = rows[0]
                    log("persisted_incident", marker=marker)
        elif (
            status["valid"]
            and status["session"] > fault["session"]
            and not status["pending"]
            and s.generation == status["session"]
            and s.stats["assessments"] > initial_assessments
            and all(s.stats[k] > family_counts[k] for k in NAMES)
        ):
            assert now() >= fault["current_received"] + 300000
            assert marker is not None and blocked > 0 and quiet_samples > 0
            rows = c.db.read("SELECT body FROM collector WHERE name=?", "volume_fence_v1")
            assert rows == [dict(kind="volume_fence_v1", blocked=False, incidents=[])]
            assert not c.db.disputed_intervals()
            sample("recovered")
            log(
                "recovery_observed",
                blocked_samples=blocked,
                quiet_samples=quiet_samples,
                recovery_count=count,
            )
            recovered = True
            break
        if time.monotonic() - last_sample >= 30:
            sample("recovery_wait")
            last_sample = time.monotonic()
        time.sleep(1)
    assert recovered, "natural volume recovery not demonstrated within 15 minutes"
    recovery_session = c.generation
    past = c.stats.copy()
    until = time.monotonic() + 60
    while time.monotonic() < until:
        assert c.generation == recovery_session and c.state == "connected"
        time.sleep(1)
    assert c.generation == recovery_session and len(c.acks) == 9
    assert c.status()["valid"]
    assert all(c.stats[k] > past[k] for k in ("heartbeat", "trades", *STEPS))
    assert not s.stats["exceptions"] and files() == sha
    sample("recovered_60s")
    log("complete", session=recovery_session, blocked_samples=blocked, quiet_samples=quiet_samples)
except Exception as exc:
    log("failed", error=type(exc).__name__, last_disconnect=c.disconnect_evidence())
    raise
finally:
    s.close()
    c.close()
