"""Synthetic negative controls for the independent verifier, never used as live evidence."""

import pytest
from verify_phase6 import PERIODS, verify


def series():
    rows = [dict(event="boot", utc=0, commit="a" * 40)]
    for i in range(121):
        rows.append(
            dict(
                event="minute",
                utc=60000 * i,
                i=i,
                session=1,
                acks=9,
                closed=dict.fromkeys(PERIODS, i),
                market=dict.fromkeys(["trades", "heartbeat", *PERIODS], i),
                cycles=i,
                assessments=i,
                blocked=0,
                duplicates=0,
                duplicate_messages=0,
                failures={},
                exceptions=0,
                quality="live",
                disputes=0,
                metrics=dict(failed=0, monitor_signal=i, runs=i, queue={}, rss_peak_kib=1),
                db_bytes=1,
                rss_kib=1,
                signals={},
                task_quality={},
                jobs={"已完成": 48, "已取消": 24, "已失败": 24},
            )
        )
        if i and not i % 5:
            rows.append(
                dict(
                    event="jobs",
                    i=i,
                    utc=60000 * i,
                    states=["已完成", "已完成", "已取消", "已失败"],
                )
            )
    return rows + [
        dict(event="continuous", utc=7200000, session=1, seconds=7200),
        dict(event="disconnect", utc=7200100, session=1, checks=8),
        dict(event="blocked", utc=7200200, state="gap"),
        dict(event="recovered", utc=7202100, session=2, checks=16, seconds=2),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"session": 2},
        {"i": 4},
        {"duplicate_messages": 1},
        {"acks": 8},
        {"utc": 450000},
        {"failures": {"task": 1}},
        {"cycles": 1},
    ],
)
def test_reject_splices(change):
    rows = series()
    assert verify(rows, "a" * 40)["samples"] == 121
    rows[1].update(change)
    with pytest.raises(AssertionError):
        verify(rows, "a" * 40)
