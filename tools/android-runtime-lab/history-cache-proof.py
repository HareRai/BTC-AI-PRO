"""Offline historical-cache experiment only. Not imported by the live gate.

Persist the original twice-observed REST pair and revalidate at its actual
observation time. The plan is for historical acquisition, never a strategy
readiness assertion. No network I/O or timestamp rewriting.
"""
import hashlib
import json
import sqlite3
from pathlib import Path

from app.archive import boundary
from app.market import STEPS
from closed_feed import confirmed_period

SCHEMA = "BingX-BTC-USDT-double-observed-v1"
MAX_BYTES = 600_000
MAX_AGE = 3_600_000


def encode(pair):
    return json.dumps(pair, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def validate(period, observed, pair):
    if period not in STEPS or type(observed) is not int or observed < 1_500_000_000_000:
        raise ValueError("invalid observation")
    # Use the actual second response time, not an invented fresh timestamp.
    if pair[1]["received"] != observed:
        raise ValueError("invalid observation timestamp")
    return confirmed_period(period, pair, observed)


class ArchiveProof:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS history_cache ("
                        "period TEXT PRIMARY KEY, schema TEXT NOT NULL, observed INTEGER NOT NULL,"
                        "body TEXT NOT NULL, digest TEXT NOT NULL)")
        self.db.commit()

    def close(self):
        self.db.close()

    def put(self, period, pair):
        observed = pair[1]["received"]
        validate(period, observed, pair)
        body = encode(pair)
        if len(body.encode()) > MAX_BYTES:
            raise ValueError("oversized body")
        digest = hashlib.sha256(body.encode()).hexdigest()
        # Replace only this disposable cache, not a report or strategy history.
        # A delayed or repeated writer cannot overwrite a newer observation.
        with self.db:
            self.db.execute("INSERT INTO history_cache VALUES (?,?,?,?,?) "
                            "ON CONFLICT(period) DO UPDATE SET schema=excluded.schema,"
                            "observed=excluded.observed,body=excluded.body,digest=excluded.digest "
                            "WHERE excluded.observed>history_cache.observed",
                            (period, SCHEMA, observed, body, digest))

    def plan(self, at):
        if type(at) is not int or at < 1_500_000_000_000:
            raise ValueError("invalid planning time")
        cached, missing = {}, []
        for period in STEPS:
            row = self.db.execute("SELECT schema,observed,body,digest FROM history_cache "
                                  "WHERE period=?", (period,)).fetchone()
            try:
                schema, observed, body, digest = row
                if (schema != SCHEMA or type(observed) is not int or not 0 <= at-observed <= MAX_AGE
                    or len(body.encode()) > MAX_BYTES
                    or hashlib.sha256(body.encode()).hexdigest() != digest
                    or boundary(period, observed) != boundary(period, at)):
                    raise ValueError("missing, expired, changed, or corrupt historical cache")
                pair = json.loads(body)
                checked = validate(period, observed, pair)
                cached[period] = {"observed": observed, "end": boundary(period, observed),
                                  "count": len(checked), "digest": digest}
            except (TypeError, ValueError, KeyError, IndexError, ArithmeticError, AttributeError):
                missing.append(period)
        # No raw cached pair is ever returned to the live replay. Two fresh
        # calls per missing period are a plan, not actual traffic.
        return {"historical_only": True, "ready": False, "publish": False,
                "cached": cached, "refresh": missing, "planned_history_requests": 2*len(missing)}
