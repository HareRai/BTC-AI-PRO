"""Read-only audit of real revisions and the exact code used for a live run."""

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.analysis.history import validate
from app.archive import boundary
from app.market import STEPS


def audit(db, events, commit):
    for name, digest in events[0]["sha256"].items():
        path = Path(name)
        assert path.is_relative_to("app") or name in (
            "migrations/versions/0005_versions.py",
            "tests/check_phase3.py",
        )
        assert ".." not in path.parts
        code = subprocess.check_output(["git", "show", f"{commit}:backend/{name}"])
        assert hashlib.sha256(code).hexdigest() == digest
    print(json.dumps(dict(commit=commit, matched=len(events[0]["sha256"]))))
    for at, body in db.execute("SELECT at,body FROM events WHERE kind='revision' ORDER BY id"):
        old, new = json.loads(body)
        i, t = old["interval"], old["time"]
        versions = db.execute(
            "SELECT seen,retired,payload FROM analysis_versions WHERE i=? AND t=? AND state='confirmed' ORDER BY id",
            (i, t),
        ).fetchall()

        def matches(a, b):
            return all(a[k] == b[k] for k in ("open", "high", "low", "close", "volume"))

        previous = [
            x
            for x in versions
            if x[0] <= at and x[1] is not None and matches(json.loads(x[2]), old)
        ]
        later = [x for x in versions if x[0] >= at and matches(json.loads(x[2]), new)]
        if not previous or not later:
            print(json.dumps(dict(interval=i, open=t, revision=at, observed=False)))
            continue
        for item, expected in ((previous[-1], old), (later[0], new)):
            seen = item[0]
            end = boundary(i, seen)
            rows = db.execute(
                """SELECT payload,seen FROM analysis_versions WHERE i=? AND t>=? AND t<? AND seen<=? AND (retired IS NULL OR retired>?) AND state='confirmed' ORDER BY t""",
                (i, end - 640 * STEPS[i], end, seen, seen),
            ).fetchall()
            bars = [dict(json.loads(x), available=s, quality="confirmed") for x, s in rows]
            validate(i, bars, seen)
            assert any(b["time"] == t and matches(b, expected) for b in bars)
        assert previous[-1][1] <= later[0][0]
        print(
            json.dumps(
                dict(
                    interval=i,
                    open=t,
                    revision=at,
                    observed=True,
                    old_seen=previous[-1][0],
                    retired=previous[-1][1],
                    new_seen=later[0][0],
                    changed=[
                        k for k in ("open", "high", "low", "close", "volume") if old[k] != new[k]
                    ],
                )
            )
        )
    print(
        json.dumps(
            dict(
                events=dict(db.execute("SELECT kind,count(*) FROM events GROUP BY kind")),
                disputed=db.execute("SELECT count(*) FROM disputed").fetchone()[0],
            )
        )
    )


if __name__ == "__main__":
    with sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        audit(
            db,
            [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()],
            sys.argv[3],
        )
