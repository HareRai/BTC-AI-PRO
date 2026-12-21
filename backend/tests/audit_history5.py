"""Audit a pinned public download. Quarantine a whole prefix, never repair prices."""

import gzip
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from app.backtest.data import MINUTE, SETTLE, Snapshot, aggregate, digest
from app.market import STEPS, Invalid
from app.strategy.repository import dump


def audit(path, expected):
    if digest(path) != expected:
        raise Invalid("source digest")
    rows: dict = {k: {} for k in (*STEPS, "funding")}
    duplicates: Counter = Counter()
    with gzip.open(path, "rt") as f:
        header = json.loads(next(f))
        last = None
        for line in f:
            page = json.loads(line)
            if last or "unavailable" in page:
                raise Invalid("incomplete download")
            if page.get("complete"):
                last = page
                continue
            k = page["k"]
            duplicates[k] += page["duplicates"]
            for t, *fields in page["rows"]:
                x = tuple(map(Decimal, fields))
                if t in rows[k]:
                    if rows[k][t] != x:
                        raise Invalid("revision")
                    duplicates[k] += 1
                rows[k][t] = x
    if not last:
        raise Invalid("no footer")
    summary = {}
    conflicts = []
    minutes = rows["1m"]
    min_time = min(minutes)
    for k, native in rows.items():
        step = STEPS.get(k, SETTLE)
        times = sorted(native)
        missing = sum((b - a) // step - 1 for a, b in zip(times, times[1:]))
        info = dict(
            first=times[0],
            last_open=times[-1],
            count=len(times),
            duplicates=duplicates[k],
            internal_gaps=missing,
        )
        summary[k] = info
        if k in ("1m", "funding"):
            continue
        checks = volume = 0
        for t in times:
            if t < min_time:
                continue
            candle = aggregate([minutes[j] for j in range(t, t + step, MINUTE)])
            checks += 1
            volume += int(native[t][4] != candle[4])
            if candle[:4] != native[t][:4]:
                conflicts.append(
                    dict(period=k, open=t, end=t + step, native=native[t], aggregated=candle)
                )
        info.update(overlap=checks, volume_diff=volume)
    return dict(original=expected, header=header, footer=last, native=summary, conflicts=conflicts)


def quarantine(path, expected, out):
    report = audit(path, expected)
    conflicts = report["conflicts"]
    if not conflicts:
        raise Invalid("no conflicts to quarantine")
    cutoff = max(x["end"] for x in conflicts)
    # Preserve higher-period native warm-up ONLY for resolutions that passed
    # the entire original OHLC comparison. Cut every finer resolution together.
    largest = max(STEPS[x["period"]] for x in conflicts)
    affected = [k for k, v in STEPS.items() if v <= largest]
    report.update(cutoff=cutoff, quarantined=affected)
    if digest(path) != expected:
        raise Invalid("source changed")
    with (
        gzip.open(path, "rt") as f,
        Path(out).open("xb") as file,
        gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as g,
    ):
        header = json.loads(next(f))
        header.update(parent=expected, cutoff=cutoff, quarantined=affected)
        g.write((dump(header) + "\n").encode())
        for line in f:
            page = json.loads(line)
            if page.get("k") in affected:
                page["rows"] = [r for r in page["rows"] if r[0] >= cutoff]
                if not page["rows"]:
                    continue
            g.write((dump(page) + "\n").encode())
    if digest(path) != expected:
        raise Invalid("source changed")
    data = Snapshot(out, digest(out))
    report["verified"] = data.quality
    return report


if __name__ == "__main__":
    print(dump(quarantine(*sys.argv[1:])))
