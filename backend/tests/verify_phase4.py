"""Check an exported phase 4 JSONL against the checked-out backend and a pinned SHA."""

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from itertools import pairwise
from pathlib import Path

INTERVALS = ("1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w")
STRATEGIES = ("趋势跟随", "趋势回调", "结构突破", "震荡区间", "假突破反转", "多周期共振")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def manifest(root):
    files = [
        *(root / "app").rglob("*.py"),
        *(root / "migrations").rglob("*.py"),
        root / "requirements.txt",
        root / "tests/check_phase4.py",
    ]
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files
    }


def verify(rows, commit, expected):
    require(len(rows) >= 128, "incomplete log")
    boot = rows[0]
    require(re.fullmatch("[0-9a-f]{40}", commit) and boot["commit"] == commit, "commit")
    require(boot["sha256"] == expected and expected, "source mismatch")
    require(all(b["utcMs"] >= a["utcMs"] for a, b in pairwise(rows)), "clock regression")
    events = [r["event"] for r in rows]
    require(events[0] == "boot" and events[-1] == "complete", "incomplete")
    core = [r for r in rows if r["event"] != "waiting"]
    order = ["boot", "start", "initial"] + ["minute"] * 120
    order += ["continuous", "drill_start", "paused", "recovered", "complete"]
    require([r["event"] for r in core] == order, "missing or unexpected events")
    require(core[1]["contract"]["symbol"] == "BTC-USDT", "contract")
    samples = core[2:-5]
    first, last = samples[0], samples[-1]
    run, drill, paused, end, complete = core[-5:]
    session = first["session"]
    require(math.isfinite(run["seconds"]) and run["seconds"] >= 7200, "short run")
    require(last["utcMs"] - first["utcMs"] >= 7200000, "short wall time")
    require(run["initial_session"] == run["final_session"] == session, "wrong session")
    require(run["errors"] == 0 and end["counters"].get("exceptions", 0) == 0, "exceptions")
    for row in samples:
        require(row["session"] == session and row["acks"] == 9, "subscription loss")
        require(row["connection"] == "connected", "disconnected")
        require(row["market"]["disconnects"] == first["market"]["disconnects"], "interruption")
    for a, b in pairwise(samples):
        require(50000 <= b["utcMs"] - a["utcMs"] <= 70000, "minute cadence")
        for k in ("heartbeat", "trades", *INTERVALS):
            require(b["market"][k] > a["market"][k], "no progress: " + k)
        require(b["counters"]["cycles"] > a["counters"]["cycles"], "stalled scheduler")
    for name in STRATEGIES:
        require(last["counters"][name] > first["counters"][name], "unassessed: " + name)
    for row in (first, end):
        for k in INTERVALS:
            require(row["rows"][k] > 0, "missing data: " + k)
            require(re.fullmatch("[0-9a-f]{64}", row["confirmed_hashes"][k]), "window digest")
    require(drill["session"] == session and paused["live"] != "live", "no pause")
    require(end["session"] == complete["session"] > session, "no reconnection")
    require(end["assessed_session"] == end["session"], "wrong recovery session")
    require(end["live"] == "live" and end["acks"] == 9 and not end["pending"], "not ready")
    require(end["market"]["rechecked"] >= drill["market"]["rechecked"] + 8, "recheck")
    require(end["counters"]["assessments"] > drill["counters"]["assessments"], "no reassessment")
    require(end["disputed"] == 0, "disputed windows")
    return {
        "commit": commit,
        "source_files": len(expected),
        "start_ms": first["utcMs"],
        "end_ms": last["utcMs"],
        "seconds": run["seconds"],
        "session": session,
        "samples": len(samples),
        "states": dict(Counter(x["live"] for x in samples)),
        "market_delta": {k: v - first["market"][k] for k, v in last["market"].items()},
        "assessments": last["counters"]["assessments"] - first["counters"]["assessments"],
        "published_by_end": last["published"],
        "revisions_by_end": last["revisions"],
        "recovery_ms": end["utcMs"] - drill["utcMs"],
        "recovered_session": end["session"],
        "remaining_disputes": end["disputed"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("commit", help="Full Git commit from the live Actions run")
    args = parser.parse_args()
    records = [json.loads(line) for line in args.log.read_text(encoding="utf-8").splitlines()]
    report = verify(records, args.commit, manifest(Path(__file__).resolve().parents[1]))
    print(json.dumps(report, ensure_ascii=False, indent=2))
