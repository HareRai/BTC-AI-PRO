"""Replay a real logged observation. Does not write to the database."""

import json
import sqlite3
import sys
import time

from reference import compare, reference

from app.analysis.history import decode, validate
from app.analysis.service import DEFAULT, Cache
from app.archive import boundary
from app.market import STEPS


def replay(db, t):
    cache = Cache()
    for i, step in STEPS.items():
        end = boundary(i, t)
        rows = decode(
            db.execute(
                """SELECT state,payload,seen FROM analysis_versions WHERE i=? AND t>=? AND t<? AND seen<=? AND (retired IS NULL OR retired>?) ORDER BY t""",
                (i, end - DEFAULT.window * step, end, t, t),
            )
        )
        validate(i, rows, t)
        start = time.perf_counter()
        result, s = cache.get(i, rows, DEFAULT, {})
        ms = (time.perf_counter() - start) * 1000
        errors = compare(s.points, reference(rows, step))
        print(
            json.dumps(
                dict(
                    utcMs=time.time_ns() // 1000000,
                    as_of=t,
                    interval=i,
                    n=len(rows),
                    end=end,
                    hash=result["input_hash"],
                    ms=ms,
                    structure=result["market_structure"]["state"],
                    areas=len(result["support_zones"] + result["resistance_zones"]),
                    reasons=result["analysis_reasons"],
                    counts_max_abs=errors,
                ),
                ensure_ascii=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    replay(sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True), int(sys.argv[2]))
