"""BingX live only. A dedicated, empty BTC_DB. Never logs account inputs."""

import hashlib
import json
import os
import resource
import socket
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
                Path("tests/check_phase4.py"),
                Path("requirements.txt"),
            ]
        )
    }


def sample(label):
    with s.lock, c.db.engine.connect() as conn:
        stats = c.stats.copy()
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
            quote_time=c.item("price").get("time"),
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
    session = c.generation
    log("start", contract=s.contract)
    start = time.monotonic()
    previous, cycles = sample("initial")
    for j in range(1, 121):
        time.sleep(max(0, start + j * 60 + 1 - time.monotonic()))
        current, completed = sample("minute")
        assert completed > cycles, "strategy scheduler stalled"
        assert c.generation == session and len(c.acks) == 9
        cycles = completed
        assert all(current[k] > previous[k] for k in ("heartbeat", "trades", *STEPS))
        previous = current
    assert files() == sha
    log(
        "continuous",
        seconds=time.monotonic() - start,
        initial_session=session,
        final_session=c.generation,
        errors=s.stats["exceptions"],
    )
    assert all(s.stats[k] > 1 for k in NAMES)
    assert not s.stats["exceptions"]
    assert c.generation == session and len(c.acks) == 9
    ready(c.generation, 0)
    session = c.generation
    count = s.stats["assessments"]
    sample("drill_start")
    rechecked = c.stats["rechecked"]
    drill = time.monotonic()
    c.ws.socket.shutdown(socket.SHUT_RDWR)
    for _ in range(100):
        if not c.status()["valid"]:
            break
        time.sleep(0.05)
    assert not c.status()["valid"]
    assert not s.summary()["ready"]
    sample("paused")
    ready(session + 1, count)
    sample("recovered")
    assert len(c.acks) == 9 and not c.pending and not c.db.disputed_intervals()
    assert not s.stats["exceptions"] and files() == sha
    assert c.stats["rechecked"] >= rechecked + len(STEPS)
    log(
        "complete",
        session=c.generation,
        assessments=s.stats["assessments"],
        recovery_seconds=time.monotonic() - drill,
    )
except Exception as exc:
    log("failed", error=type(exc).__name__, last_disconnect=c.disconnect_evidence())
    raise
finally:
    s.close()
    c.close()
