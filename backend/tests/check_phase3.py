"""Live only. Dedicated migrated BTC_DB, UTC milliseconds."""

import hashlib
import json
import resource
import socket
import time
from pathlib import Path

from app.analysis.service import Engine
from app.collector import STEPS, Collector, now
from app.storage import database


def log(event, **fields):
    print(json.dumps(dict(utcMs=now(), event=event, **fields), ensure_ascii=False), flush=True)


def sample():
    a = engine.run(c)
    ends = a["timeframe_alignment"]
    if a["critical_conflict"]:
        assert a["trend_score"] is None
    for f in a["frames"].values():
        for z in f["support_zones"] + f["resistance_zones"]:
            assert (
                z["seed_formed_at"]
                <= z["formed_at"]
                <= z["formed_available_at"]
                <= z["available_at"]
                <= a["as_of"]
            )
            assert all(x["time"] >= z["formed_available_at"] for x in z["events"])
    log(
        "sample",
        state=c.state,
        generation=c.generation,
        acks=len(c.acks),
        stats=c.stats,
        as_of=a["as_of"],
        ends=ends,
        missing=a["missing"],
        quality={i: x["data_quality"] for i, x in a["frames"].items()},
        metrics=engine.metrics(),
        critical=a["critical_conflict"],
        pairs=len(a["conflict_pairs"]),
        score=a["trend_score"],
        rssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    for i, f in a["frames"].items():
        if f["analysis_validity"]:
            assert f["available_at"] <= a["as_of"] and ends[i] <= a["as_of"]
    return a


def ready(g):
    for j in range(210):
        if c.generation >= g and c.status()["valid"]:
            a = sample()
            if not a["missing"]:
                return a
        elif j % 20 == 0:
            log("waiting", status=c.status())
        time.sleep(1)
    raise TimeoutError


engine = Engine()
c = Collector(database())
log(
    "start",
    sha256={
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [
            *sorted(Path("app").rglob("*.py")),
            Path("tests/check_phase3.py"),
            Path("migrations/versions/0005_versions.py"),
        ]
    },
)
try:
    assert c.start()
    first = ready(1)
    g = c.generation
    start = time.monotonic()
    previous = c.stats.copy()
    for n in range(1, 61):
        time.sleep(max(0, start + n * 60 + 1 - time.monotonic()))
        sample()
        assert c.generation == g and len(c.acks) == 9 and c.state == "connected"
        assert all(c.stats[k] > previous[k] for k in ("heartbeat", "trades", *STEPS))
        previous = c.stats.copy()
    last = ready(g)
    assert last["timeframe_alignment"]["1m"] > first["timeframe_alignment"]["1m"]
    log("continuous", seconds=time.monotonic() - start)
    c.ws.socket.shutdown(socket.SHUT_RDWR)
    for _ in range(100):
        if not c.status()["valid"]:
            break
        time.sleep(0.02)
    assert not sample()["analysis_validity"]
    ready(g + 1)
    log("recovered", status=c.status())
finally:
    c.close()
