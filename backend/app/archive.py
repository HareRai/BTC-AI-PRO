"""Store only exchange-confirmed closed candles. Times are half-open UTC ranges."""

import argparse
import fcntl
import json
import os
import time
from decimal import Decimal

import httpx

from .candle_archive import normalize
from .data_version import digest
from .market import STEPS, SYMBOL, Invalid, Market, bars
from .storage import database


def now():
    return time.time_ns() // 1000000


def boundary(i, t):
    offset = 345600000 if i == "1w" else 0
    return (t - offset) // STEPS[i] * STEPS[i] + offset


def candle(i, row, at, source):
    value = normalize(row, i, at)
    r = dict(
        time=value.time,
        closed=value.closed,
        **{k: format(getattr(value, k), "f") for k in ("open", "high", "low", "close", "volume")},
    )
    r.update(
        symbol=SYMBOL,
        interval=i,
        end=value.time + STEPS[i],
        source=source,
        updated=at,
        quality="pending" if r["closed"] else "forming",
    )
    if Decimal(str(r["high"])) > Decimal(str(r["low"])) * 2:
        raise Invalid("abnormal range")
    return r


def equal(a, b):
    return all(
        Decimal(str(a[k])) == Decimal(str(b[k])) for k in ("open", "high", "low", "close", "volume")
    )


def describe(i, rows, start=0, end=None):
    """Valid spans and physical spans share the same half-open bounds."""
    step = STEPS[i]
    physical: list[list[int]] = []
    valid: list[list[int]] = []
    disputed: list[int] = []
    pending: list[int] = []
    count = stored = 0
    for t, state, *_ in rows:
        stored += 1
        if not physical or physical[-1][1] != t:
            physical.append([t, t + step])
        else:
            physical[-1][1] += step
        if state != "confirmed":
            (disputed if state == "disputed" else pending).append(t)
            continue
        count += 1
        if not valid or valid[-1][1] != t:
            valid.append([t, t + step])
        else:
            valid[-1][1] += step
    left = start or (physical[0][0] if physical else 0)
    right = end or (physical[-1][1] if physical else left)

    def missing(spans):
        cursor = left
        result = []
        for a, b in spans:
            if a > cursor:
                result.append([cursor, a])
            cursor = b
        if right > cursor:
            result.append([cursor, right])
        return result

    gaps = missing(valid)
    return dict(
        interval=i,
        count=count,
        continuous=valid,
        gaps=gaps,
        disputed=disputed,
        pending=pending,
        usable=bool(count and not gaps),
        physical=dict(count=stored, continuous=physical, gaps=missing(physical)),
    )


class Archive:
    def __init__(self, engine):
        self.engine = engine

    def read(self, sql, *args):
        with self.engine.connect() as c:
            return [json.loads(r[0]) for r in c.exec_driver_sql(sql, args)]

    def save(self, table, key, obj, conn=None):
        if table not in {"snapshots", "funding", "progress", "collector"}:
            raise Invalid("table")
        if conn is None:
            with self.engine.begin() as c:
                return self.save(table, key, obj, c)
        conn.exec_driver_sql(f"INSERT OR REPLACE INTO {table} VALUES (?,?)", (key, json.dumps(obj)))

    def event(self, kind, body, conn=None):
        if conn is None:
            with self.engine.begin() as c:
                return self.event(kind, body, c)
        conn.exec_driver_sql(
            "INSERT INTO events(at,kind,body) VALUES (?,?,?)", (now(), kind, json.dumps(body))
        )

    def recent(self, i, before, limit):
        return self.read(
            "SELECT body FROM candles WHERE i=? AND t<? ORDER BY t DESC LIMIT ?", i, before, limit
        )[::-1]

    def disputed_intervals(self):
        with self.engine.connect() as c:
            return [r[0] for r in c.exec_driver_sql("SELECT DISTINCT i FROM disputed ORDER BY i")]

    def page(self, i, before, limit, *, version_window=None):
        # Bind the returned page and analysis version to one read snapshot.
        with self.engine.connect() as c:
            c.exec_driver_sql("BEGIN")
            if version_window:
                stamp = now()
                records = {}
                for key in {i, "1d", "1w"}:
                    end = boundary(key, stamp)
                    records[key] = c.exec_driver_sql(
                        "SELECT state,payload,0 FROM inventory WHERE i=? AND t>=? AND t<? ORDER BY t",
                        (key, end - version_window * STEPS[key], end),
                    ).fetchall()
                version = digest(i, records)
            rows = c.exec_driver_sql(
                """SELECT t,state,payload FROM inventory WHERE i=? AND t<?
                   ORDER BY t DESC LIMIT ?""",
                (i, before, limit),
            ).fetchall()[::-1]
        quality = describe(i, rows)
        if version_window:
            quality["data_version"] = version
        history = [
            dict(json.loads(payload), quality=state)
            for _, state, payload in rows
            if state == "confirmed"
        ]
        return history, quality, rows[0][0] if len(rows) == limit else None

    def coverage(self, i, start=0, end=None):
        with self.engine.connect() as c:
            rows = c.exec_driver_sql(
                "SELECT t,state FROM inventory WHERE i=? AND t>=? AND t<? ORDER BY t",
                (i, start, end or now()),
            )
            return describe(i, rows, start, end)

    def fetch(self, m, i, **params):
        timing: dict[str, int] = {}
        rows = m.get("klines", interval=i, _timing=timing, **params)
        if set(timing) != {"requested", "received"}:
            raise Invalid("missing request evidence")
        return rows, timing["requested"], timing["received"]

    def verified(self, i, rows, requested, at):
        if type(requested) is not int or type(at) is not int or requested > at:
            raise Invalid("invalid request timing")
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise Invalid("shape")
        normalized = [candle(i, r, at, "BingX REST") for r in rows]
        valid = bars(normalized, i, at)
        closed = []
        for row in valid:
            if row["closed"]:
                if row["end"] > requested:
                    raise Invalid("crossed close")
                closed.append(dict(row, requested=requested, quality="confirmed"))
        if not closed:
            raise Invalid("no closed candles")
        return closed

    def ingest(
        self,
        m,
        i,
        rows,
        at,
        job=None,
        *,
        requested,
        expected_end,
        overlap=None,
        expected_start=None,
    ):
        try:
            new = self.verified(i, rows, requested, at)
            if (
                new[-1]["end"] != expected_end
                or (overlap is not None and new[0]["time"] > overlap)
                or (
                    expected_start is not None
                    and (
                        new[0]["time"] != expected_start
                        or any(row["time"] >= expected_end for row in rows)
                    )
                )
            ):
                raise Invalid("incomplete page")
        except Invalid as exc:
            self.event(
                "invalid_page",
                dict(i=i, requested=requested, received=at, end=expected_end, reason=str(exc)),
            )
            raise

        # Commit all quarantines with evidence BEFORE any network recheck.
        # A failed second read or process crash must leave every suspect key isolated.
        review = []
        writes = []
        with self.engine.begin() as c:
            c.exec_driver_sql("BEGIN IMMEDIATE")
            old = {
                t: dict(json.loads(payload), quality=state)
                for t, state, payload in c.exec_driver_sql(
                    "SELECT t,state,payload FROM inventory WHERE i=? AND t>=? AND t<?",
                    (i, new[0]["time"], expected_end),
                )
            }
            for row in new:
                t = row["time"]
                previous = old.get(t)
                unchanged = previous is not None and equal(previous, row)
                # Replacing a confirmed duplicate would retire its observation version.
                # Pending and disputed rows still require their usual confirmation path.
                if previous and previous["quality"] == "confirmed" and unchanged:
                    continue
                writes.append(row)
                if previous and (previous["quality"] == "disputed" or not unchanged):
                    self.event("recheck" if unchanged else "conflict", [previous, row], c)
                    c.exec_driver_sql("INSERT OR IGNORE INTO disputed VALUES (?,?)", (i, t))
                    c.exec_driver_sql(
                        """UPDATE market_candles SET quality='disputed'
                        WHERE exchange='BingX' AND symbol='BTC-USDT' AND interval=? AND open_ms=?""",
                        (i, t),
                    )
                    review.append((previous, row))

        # One independent, exact-window request per suspect key, even if the
        # candidate matches the pre-dispute value. No network I/O under SQLite locks.
        evidence = []
        for previous, row in review:
            t = row["time"]
            try:
                check, start, received = self.fetch(
                    m, i, startTime=t, endTime=row["end"] - 1, limit=1
                )
                again = self.verified(i, check, start, received)
                if (
                    len(check) != 1
                    or again[0]["time"] != t
                    or not equal(again[0], row)
                    or start < at
                ):
                    self.event("mismatch", [row, again[0]])
                    raise Invalid("unresolved revision")
                evidence.append((previous, again[0]))
            except Exception as exc:
                self.event("review_failed", dict(i=i, time=t, reason=type(exc).__name__))
                raise

        with self.engine.begin() as c:
            c.exec_driver_sql("BEGIN IMMEDIATE")
            if writes:
                c.exec_driver_sql(
                    """INSERT OR REPLACE INTO market_candles
                    (exchange,symbol,interval,open_ms,open,high,low,close,volume,closed,received_ms,end_ms,quality,requested_ms)
                    VALUES ('BingX','BTC-USDT',?,?,?,?,?,?,?,1,?,?,'confirmed',?)""",
                    [
                        (
                            i,
                            r["time"],
                            r["open"],
                            r["high"],
                            r["low"],
                            r["close"],
                            r["volume"],
                            at,
                            r["end"],
                            requested,
                        )
                        for r in writes
                    ],
                )
            for previous, proof in evidence:
                self.event(
                    "resolved" if equal(previous, proof) else "revision", [previous, proof], c
                )
                c.exec_driver_sql("DELETE FROM disputed WHERE i=? AND t=?", (i, proof["time"]))
            if job:
                self.save(
                    "progress", job, dict(next=expected_end, updated=at, requested=requested), c
                )
        return new

    def download(self, m, i, start, end):
        step = STEPS[i]
        if (
            start >= end
            or end > boundary(i, now())
            or any(boundary(i, t) != t for t in (start, end))
        ):
            raise Invalid("use closed aligned [start,end)")
        job = f"{i}:{start}"
        state = self.read("SELECT body FROM progress WHERE job=?", job)
        cursor = state[0]["next"] if state and "requested" in state[0] else start
        if cursor > start:
            gaps = self.coverage(i, start, min(cursor, end))["gaps"]
            if gaps:
                cursor = gaps[0][0]
        while cursor < end:
            left = cursor - step if cursor > start else cursor
            right = min(left + step * 500, end)
            try:
                rows, requested, at = self.fetch(m, i, startTime=left, endTime=right - 1, limit=500)
                self.ingest(
                    m,
                    i,
                    rows,
                    at,
                    job,
                    requested=requested,
                    expected_start=left,
                    expected_end=right,
                )
                cursor = right
            except ValueError as exc:
                self.event("download_error", dict(i=i, start=left, end=right, error=str(exc)[:60]))
                raise
        return self.coverage(i, start, end)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("interval", choices=STEPS)
    p.add_argument("--start", type=int)
    p.add_argument("--end", type=int)
    a = p.parse_args()
    db = Archive(database())
    with (
        open(os.path.realpath(db.engine.url.database) + ".collector.lock", "a") as handle,
        httpx.Client(timeout=15) as client,
    ):
        if a.start is not None:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(
            json.dumps(
                db.coverage(a.interval)
                if a.start is None
                else db.download(
                    Market(client), a.interval, a.start, a.end or boundary(a.interval, now())
                )
            )
        )
