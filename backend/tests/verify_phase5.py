"""Offline independent integrity checks for the manual integrated soak evidence."""

import hashlib
import json
import sys
from pathlib import Path


def require(ok, name):
    if not ok:
        raise ValueError(name)


def verify(file, revision):
    payload = Path(file).read_bytes()
    data = [json.loads(line) for line in payload.splitlines()]
    first, last = data[0], data[-1]
    require(first["event"] == "boot" and last["event"] == "complete", "incomplete")
    require(first["commit"] == revision and len(revision) == 40, "commit")
    files = [
        *Path("app").rglob("*.py"),
        *Path("migrations").rglob("*.py"),
        Path("requirements.txt"),
        Path("requirements-dev.txt"),
        Path("tests/check_phase5.py"),
    ]
    source = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    require(first["sha"] == source, "runtime files")
    require(all(x["utc"] <= y["utc"] for x, y in zip(data, data[1:])), "clock")
    events = iter(data[1:-1])
    minutes = []
    ids = set()
    completed = set()
    for i in range(121):
        if i % 5 == 1:
            batch = next(events)
            require(batch["event"] == "batch" and batch["i"] == i, "batch")
            labels = [*batch["queued"], batch["cancelled"], batch["missing"]]
            require(len(labels) == 4 and len(set(labels) - ids) == 4, "duplicate task")
            ids.update(labels)
        item = next(events)
        require(item["event"] == "minute" and item["i"] == i, "sample")
        require(item["session"] == last["session"] and item["acks"] == 9, "session")
        require(not item["exceptions"], "scheduler errors")
        if minutes:
            old = minutes[-1]
            require(50000 <= item["utc"] - old["utc"] <= 70000, "interval")
            require(item["api"] > old["api"] and item["cycles"] > old["cycles"], "progress")
            for key in ["heartbeat", "trades", "1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"]:
                require(item["market"][key] > old["market"][key], key)
        minutes.append(item)
        if i and not i % 5:
            check = next(events)
            require(check["event"] == "verified" and check["i"] == i, "verification")
            require("预热" in check["error"] and len(check["checksum"]) == 64, "job")
            completed.add(check["checksum"])
            require(item["rows"] > minutes[i - 5]["rows"], "no persisted results")
    require(next(events, None) is None and len(ids) == 96, "unexpected events")
    final = minutes[-1]
    require(final["states"] == {"已完成": 48, "已取消": 24, "已失败": 24}, "terminal states")
    require(last["seconds"] >= 7200 and final["utc"] - minutes[0]["utc"] >= 7200000, "duration")
    require(last["completed"] == 48 and len(completed) == 24, "distinct experiments")
    return dict(
        commit=revision,
        source_files=len(files),
        log_sha256=hashlib.sha256(payload).hexdigest(),
        seconds=last["seconds"],
        start=minutes[0]["utc"],
        end=final["utc"],
        api=last["api"],
        states=final["states"],
        rows=final["rows"],
        market={k: v - minutes[0]["market"][k] for k, v in final["market"].items()},
        peak={
            k: max(x[k] for x in minutes)
            for k in ("rss_kib", "child_peak_kib", "db_bytes", "max_request_s")
        },
        cycles=final["cycles"] - minutes[0]["cycles"],
        status_counts={
            v: sum(r["live"] == v for r in minutes) for v in sorted({r["live"] for r in minutes})
        },
    )


if __name__ == "__main__":
    print(json.dumps(verify(*sys.argv[1:]), ensure_ascii=False, sort_keys=True, indent=2))
