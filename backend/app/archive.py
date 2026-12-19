"""Store only exchange-confirmed closed candles. Times are half-open UTC ranges."""

import argparse
import fcntl
import json
import os
import time
from decimal import Decimal

import httpx

from .candle_archive import normalize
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
        quality="confirmed" if r["closed"] else "forming",
    )
    if Decimal(str(r["high"])) > Decimal(str(r["low"])) * 2:
        raise Invalid("abnormal range")
    return r


def equal(a, b):
    return all(
        Decimal(str(a[k])) == Decimal(str(b[k])) for k in ("open", "high", "low", "close", "volume")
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

    def event(self, kind, body):
        with self.engine.begin() as c:
            c.exec_driver_sql(
                "INSERT INTO events(at,kind,body) VALUES (?,?,?)", (now(), kind, json.dumps(body))
            )

    def recent(self, i, before, limit):
        return self.read(
            "SELECT body FROM candles WHERE i=? AND t<? ORDER BY t DESC LIMIT ?", i, before, limit
        )[::-1]

    def coverage(self, i, start=0, end=None):
        step = STEPS[i]
        ranges: list[list[int]] = []
        gaps = []
        n = 0
        with self.engine.connect() as c:
            for (t,) in c.exec_driver_sql(
                "SELECT t FROM candles WHERE i=? AND t>=? AND t<? ORDER BY t",
                (i, start, end or now()),
            ):
                if not ranges or t != ranges[-1][1]:
                    if ranges or (start and t > start):
                        gaps.append([ranges[-1][1] if ranges else start, t])
                    ranges.append([t, t + step])
                else:
                    ranges[-1][1] += step
                n += 1
        tail = ranges[-1][1] if ranges else start
        if end and tail < end:
            gaps.append([tail, end])
        return dict(interval=i, count=n, continuous=ranges, gaps=gaps)

    def ingest(self, m, i, rows, at, job=None):
        normalized = [candle(i, r, at, "BingX REST") for r in rows]
        try:
            valid = bars(normalized, i, at)
        except Invalid:
            self.event("invalid_page", dict(i=i, at=at))
            raise
        new = [r for r in valid if r["closed"]]
        if not new:
            raise Invalid("no closed candles")
        old = {r["time"]: r for r in self.recent(i, new[-1]["end"], len(new))}
        # Re-read disputed bars outside the transaction. Never discard the previous version.
        changes = []
        for r in new:
            t = r["time"]
            if t in old and not equal(old[t], r):
                self.event("conflict", [old[t], r])
                with self.engine.begin() as c:
                    c.exec_driver_sql("INSERT OR IGNORE INTO disputed VALUES (?,?)", (i, t))
                check = m.get("klines", interval=i, startTime=t, endTime=r["end"] - 1, limit=1)
                again = bars(check, i, now())
                if len(again) != 1 or again[0]["time"] != t or not equal(again[0], r):
                    raise Invalid("unresolved revision")
                changes.append([old[t], r])
        with self.engine.begin() as c:
            c.exec_driver_sql(
                """INSERT OR REPLACE INTO market_candles
                (exchange,symbol,interval,open_ms,open,high,low,close,volume,closed,received_ms,end_ms,quality)
                VALUES ('BingX','BTC-USDT',?,?,?,?,?,?,?,1,?,?,'confirmed')""",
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
                    )
                    for r in new
                ],
            )
            c.exec_driver_sql(
                "DELETE FROM disputed WHERE i=? AND t>=? AND t<?",
                (i, new[0]["time"], new[-1]["end"]),
            )
            for pair in changes:
                c.exec_driver_sql(
                    "INSERT INTO events(at,kind,body) VALUES (?,?,?)",
                    (now(), "revision", json.dumps(pair)),
                )
            if job:
                self.save("progress", job, dict(next=new[-1]["end"], updated=at), c)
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
        cursor = state[0]["next"] if state else start
        while cursor < end:
            left = cursor - step if cursor > start else cursor
            right = min(left + step * 500, end)
            try:
                rows = m.get("klines", interval=i, startTime=left, endTime=right - 1, limit=500)
                clean = bars(rows, i, now())
                if clean[0]["time"] != left or clean[-1]["time"] != right - step:
                    raise Invalid("incomplete page")
                self.ingest(m, i, clean, now(), job)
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
