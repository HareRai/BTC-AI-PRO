"""Explicit live check. Use a dedicated empty migrated BTC_DB."""

import hashlib
import json
import socket
import sys
import time
from pathlib import Path

from app.collector import STEPS, Collector, now
from app.storage import database


def log(event):
    print(json.dumps(dict(utcMs=now(), event=event, **c.status())), flush=True)


def ready(session):
    for _ in range(180):
        if c.generation >= session and c.status()["valid"]:
            log("ready")
            return
        time.sleep(1)
    log("timeout")
    raise TimeoutError


print(
    json.dumps(
        {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path("app").glob("*.py"))
        }
    ),
    flush=True,
)
engine = database()
c = Collector(engine)
try:
    assert c.start() and not c.start()
    other = Collector(engine)
    assert not other.start()
    other.close()
    ready(1)
    if "drill" in sys.argv:
        for mode in ("close", "abort"):
            log(mode)
            n = c.generation
            if mode == "close":
                c.ws.close()
            else:
                c.ws.socket.shutdown(socket.SHUT_RDWR)
            ready(n + 1)
        c.close()
        c = Collector(engine)
        assert c.start()
        ready(1)
    else:
        start = time.monotonic()
        previous = c.stats.copy()
        for j in range(1, 31):
            time.sleep(max(0, start + j * 60 + 1 - time.monotonic()))
            log(round(time.monotonic() - start, 3))
            assert c.generation == 1 and len(c.acks) == 9 and c.state == "connected"
            assert all(c.stats[k] > previous[k] for k in ("trades", "heartbeat", *STEPS))
            previous = c.stats.copy()
    for i in STEPS:
        report = c.db.coverage(i)
        print(json.dumps(report), flush=True)
        assert report["count"] and not report["gaps"]
    log("pass")
finally:
    c.close()
