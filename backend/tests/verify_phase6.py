"""Cross-check a single immutable Actions log against this checkout's runtime."""

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

PERIODS = "1m 5m 15m 30m 1h 4h 1d 1w".split()


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def verify(rows, commit):
    if not __debug__:
        raise RuntimeError("enable assertions")

    def only(label):
        result = [x for x in rows if x["event"] == label]
        assert len(result) == 1, label
        return result[0]

    boot = only("boot")
    assert rows[0] == boot and rows[-1]["event"] == "recovered"
    assert re.fullmatch("[0-9a-f]{40}", commit) and commit == boot["commit"]
    assert all(a["utc"] <= b["utc"] for a, b in zip(rows, rows[1:]))
    samples = [x for x in rows if x["event"] == "minute"]
    assert [x["i"] for x in samples] == list(range(121))
    a, b = samples[0], samples[-1]
    assert set(b["closed"]) == set(PERIODS)
    assert all(
        x["session"] == a["session"]
        and x["acks"] == 9
        and not x["duplicate_messages"]
        and not x["exceptions"]
        and not any(x["failures"].values())
        and x["metrics"]["failed"] == 0
        for x in samples
    )
    topics = ["heartbeat", "trades", *PERIODS]
    for prev, row in zip(samples, samples[1:]):
        assert 50000 <= row["utc"] - prev["utc"] <= 70000
        assert row["cycles"] > prev["cycles"] and row["metrics"]["runs"] > prev["metrics"]["runs"]
        assert all(row["market"][k] > prev["market"][k] for k in topics)
        assert row["market"].get("disconnects", 0) == a["market"].get("disconnects", 0)
    continuous = only("continuous")
    assert a["session"] == continuous["session"]
    assert b["utc"] - a["utc"] >= 7200000 and continuous["seconds"] >= 7200
    assert abs(continuous["seconds"] - (b["utc"] - a["utc"]) / 1000) < 5
    assert (
        b["assessments"] > a["assessments"]
        and b["metrics"]["monitor_signal"] > a["metrics"]["monitor_signal"]
    )
    batches = [x for x in rows if x["event"] == "jobs"]
    assert [x["i"] for x in batches] == list(range(5, 121, 5))
    assert all(x["states"] == ["已完成", "已完成", "已取消", "已失败"] for x in batches)
    assert b["jobs"] == {"已完成": 48, "已取消": 24, "已失败": 24}
    drill, blocked, recovery = map(only, ["disconnect", "blocked", "recovered"])
    assert b["utc"] <= continuous["utc"] <= drill["utc"] <= blocked["utc"] <= recovery["utc"]
    assert blocked["state"] != "live" and drill["session"] == a["session"] < recovery["session"]
    assert recovery["checks"] >= drill["checks"] + 8
    assert abs((recovery["utc"] - drill["utc"]) / 1000 - recovery["seconds"]) < 1

    def delta(group, keys):
        return {k: b[group].get(k, 0) - a[group].get(k, 0) for k in keys}

    extra = {}
    if any("watch" in x for x in samples):
        for name in ("watch", "risk_levels", "pause_reasons"):
            assert all(name in x for x in samples)
            extra[name] = delta(name, b[name])
        assert extra["watch"]["samples"] > 0
        assert extra["watch"]["new_live_quote_stale"] == 0

    return dict(
        **extra,
        commit=commit,
        start=utc(a["utc"]),
        end=utc(b["utc"]),
        seconds=continuous["seconds"],
        session=a["session"],
        samples=len(samples),
        market=delta(
            "market",
            topics + ["disconnects", "requests", "limits", "rest_errors", "invalid", "rechecked"],
        ),
        states=dict(Counter(x["quality"] for x in samples)),
        max_disputed=max(x["disputes"] for x in samples),
        last_disputed=b["disputes"],
        strategy={
            k: b[k] - a[k] for k in ("cycles", "assessments", "blocked", "duplicates", "exceptions")
        },
        metrics=delta(
            "metrics",
            [
                "runs",
                "success",
                "failed",
                "skipped",
                "monitor_risk",
                "monitor_signal",
                "strategy_ticket",
                "attempts",
                "retries",
                "cpu_seconds",
            ],
        ),
        job_results=b["jobs"],
        queue_start=a["metrics"]["queue"],
        queue_end=b["metrics"]["queue"],
        duplicate_messages=max(x["duplicate_messages"] for x in samples),
        signals=delta("signals", b["signals"]),
        task_quality=delta("task_quality", b["task_quality"]),
        peak_kib=b["metrics"]["rss_peak_kib"],
        rss_samples_kib=[x["rss_kib"] for x in samples[::30]],
        db_bytes=b["db_bytes"],
        end_metrics=b["metrics"],
        reconnect_seconds=recovery["seconds"],
        recovered_session=recovery["session"],
    )


def main(path, commit):
    raw = Path(path).read_bytes()
    rows = [json.loads(x) for x in raw.splitlines()]
    summary = verify(rows, commit)
    files = [
        *Path("app").rglob("*.py"),
        *Path("migrations").rglob("*.py"),
        Path("requirements.txt"),
        Path("requirements-dev.txt"),
        Path("tests/check_phase5.py"),
        Path("tests/check_phase6.py"),
    ]
    assert rows[0]["sha"] == {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    print(
        json.dumps(
            dict(**summary, files=len(files), sha256=hashlib.sha256(raw).hexdigest()),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
