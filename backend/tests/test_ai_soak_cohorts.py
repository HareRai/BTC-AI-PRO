"""The soak evidence validator must detect errors shared by both AI report paths."""

from copy import deepcopy

import pytest
from check_phase7 import reported_cohorts, sample_fields, stored_cohorts, verified_replay_reports

from app.ai.backtest_evidence import COHORTS, explanation


def row(start, end, trades, rate):
    return dict(
        start=start,
        end=end,
        trades=trades,
        win_rate=rate,
        return_rate=0,
        drawdown=0,
        max_drawdown=0,
    )


@pytest.fixture
def persisted():
    return {
        "full": row(10, 40, 6, 0.5),
        "train": row(10, 20, 2, 0.5),
        "validation": row(20, 30, 1, 1),
        "holdout": row(30, 40, 3, 1 / 3),
        "rolling": dict(windows=2, trades=3, win_rate=2 / 3),
    }


def expected(persisted):
    return {k: (v if k == "rolling" else sample_fields(v)) for k, v in persisted.items()}


def actual(persisted):
    overall = persisted["full"]
    metadata = dict(start=overall["start"], end=overall["end"])
    data = metadata | dict(
        metrics=dict(
            trades=overall["trades"],
            win_rate=overall["win_rate"],
            total_return=0,
            max_drawdown=0,
            fees=0,
            slippage=0,
            funding=0,
            missing_funding=0,
        ),
        partitions={key: persisted[key] for key, _ in COHORTS},
        rolling=(persisted["rolling"] | dict(mean_return=0))
        if persisted["rolling"]["windows"]
        else None,
    )
    return {"sections": [{"id": "backtest", "text": "。".join(explanation(data)) + "。"}]}


def evidence(persisted):
    return [
        dict(
            event="replay_report",
            i=i,
            mock_provider="mock",
            persisted=expected(persisted),
            local=reported_cohorts(actual(persisted)),
            mock=reported_cohorts(actual(persisted)),
        )
        for i in range(5, 121, 5)
    ]


def test_real_renderer_and_same_source_replay_evidence(persisted):
    assert reported_cohorts(actual(persisted)) == expected(persisted)
    rows, nonzero = verified_replay_reports(evidence(persisted))
    assert len(rows) == 24
    assert nonzero == dict(full=24, train=24, validation=24, holdout=24, rolling=24)


@pytest.mark.parametrize(
    "bad", ["unavailable", "wrong", "copied_full", "changed_count", "fallback"]
)
def test_evidence_rejects_bad_cohorts_including_identical_wrong_providers(persisted, bad):
    rows = evidence(persisted)
    for kind in ("local", "mock"):
        changed = rows[-1][kind]["holdout"]
        if bad == "unavailable":
            changed["win_rate"] = None
        elif bad == "wrong":
            changed["win_rate"] = 0.7
        elif bad == "copied_full":
            changed["win_rate"] = persisted["full"]["win_rate"]
        elif bad == "changed_count":
            changed["trades"] = 4
    if bad == "fallback":
        rows[-1]["mock_provider"] = "local"
    with pytest.raises(AssertionError):
        verified_replay_reports(rows)


def test_zero_trades_requires_unavailable_and_not_inferred_zero(persisted):
    for sample in persisted.values():
        sample.update(trades=0, win_rate=None)
    assert reported_cohorts(actual(persisted)) == expected(persisted)
    assert verified_replay_reports(evidence(persisted))[1] == dict(
        full=0, train=0, validation=0, holdout=0, rolling=0
    )
    corrupt = deepcopy(persisted["train"])
    corrupt["win_rate"] = 0
    with pytest.raises(AssertionError, match="zero trades"):
        sample_fields(corrupt)


def test_nonzero_trades_and_zero_wins_is_a_numeric_zero_percent(persisted):
    persisted["holdout"]["win_rate"] = 0
    report = actual(persisted)
    assert "胜率（比例）0（0%）" in report["sections"][0]["text"]
    assert reported_cohorts(report)["holdout"]["win_rate"] == 0
    report["sections"][0]["text"] = report["sections"][0]["text"].replace(
        "0（0%）",
        "0（50%）",
        1,
    )
    with pytest.raises(AssertionError):
        reported_cohorts(report)


def test_rolling_cannot_borrow_holdout_value(persisted):
    rows = evidence(persisted)
    rows[-1]["local"]["rolling"]["win_rate"] = persisted["holdout"]["win_rate"]
    rows[-1]["mock"]["rolling"]["win_rate"] = persisted["holdout"]["win_rate"]
    with pytest.raises(AssertionError):
        verified_replay_reports(rows)


def test_old_persisted_cohort_missing_rate_is_not_accepted_for_new_soak(persisted, monkeypatch):
    import json
    from contextlib import contextmanager

    old_train = dict(persisted["train"])
    del old_train["win_rate"]
    raw = {
        "config": {"start": 10, "end": 40},
        "metrics": persisted["full"],
        "validation": {"table": persisted | {"train": old_train}},
    }

    class FakeSQL:
        def execute(self, *_):
            return self

        def fetchone(self):
            return ("已完成", json.dumps(raw))

    @contextmanager
    def fake_db():
        yield FakeSQL()

    monkeypatch.setattr("check_phase7.db", fake_db)
    with pytest.raises(AssertionError, match="missing the cohort"):
        stored_cohorts("baseline")
