"""Manual test of application restart on a restored SQLite copy with live BingX."""

import os
import sqlite3
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.audit import log
from app.main import create_app
from app.market import STEPS

source = Path(sys.argv[1])
target = Path(os.environ["BTC_DB"])
assert source.is_file() and not target.exists()
with sqlite3.connect(source) as db, sqlite3.connect(target) as backup:
    db.backup(backup)
    assert backup.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    for table in ["market_candles", "snapshots", "funding", "events", "collector", "progress"]:
        sql = "SELECT * FROM " + table + " ORDER BY rowid"
        original = db.execute(sql).fetchall()
        assert original == backup.execute(sql).fetchall()
        log(table=table, restored=len(original))
with TestClient(create_app()) as client:
    base = "/api/v1/market/"
    for _ in range(180):
        quality = client.get(base + "quality").json()
        if quality["valid"]:
            break
        time.sleep(1)
    assert quality["valid"]
    log(restarted=quality)
    for path in [
        "/health",
        "/ready",
        *[base + x for x in ("ticker", "overview", "funding", "open-interest", "depth", "trades")],
    ]:
        reply = client.get(path)
        assert reply.status_code == 200 and reply.headers["cache-control"] == "no-store"
        record = reply.json()
        if path.endswith("overview"):
            assert record["price"]["source"] == "BingX WS"
            assert all(record[k]["state"] == "live" for k in ("ticker", "premiumIndex"))
        if path.endswith("interest"):
            assert record["data"] is None and record["unit"] is None
        if path.endswith(("depth", "trades")):
            assert record["state"] == "live" and record["data"]
        if path.endswith("funding"):
            assert record["history"]
        log(path=path, status=reply.status_code, state=record.get("state"))
    for i in STEPS:
        series = client.get(base + "latest?interval=" + i).json()
        coverage = client.get(base + "coverage?interval=" + i).json()
        assert not coverage["gaps"]
        r = series["forming"]
        assert not r["closed"] and r["freshness"] == "live"
        assert series["closed"][-1]["end"] == r["time"]
        log(**coverage, forming=r["time"], source=r["source"])
