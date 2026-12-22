"""Synthetic audit of attribution only; live decisions and plan fields are untouched."""

import pytest
from test_ai_reports import owner as owner
from test_strategy import AT, QUOTE, RULE, P, sample
from test_strategy import runner as runner

from app.ai.report import strategy_details
from app.strategy.config import DEFAULT, NAMES
from app.strategy.engine import choose
from app.strategy.signals import detect


@pytest.mark.parametrize("n", range(6))
@pytest.mark.parametrize("direction", [1, -1])
def test_detector_and_choose_traces_never_change_results(n, direction):
    data = sample(n, direction)
    trace = {}
    signals = detect(data, DEFAULT, trace)
    assert signals == detect(data, DEFAULT)
    chosen = [x for x in signals if x["name"] == NAMES[n]]
    assert chosen and -direction in trace[NAMES[n]]
    args = data, chosen, QUOTE, RULE, AT, P, DEFAULT, {}
    assert choose(*args, trace) == choose(*args)
    assert trace[NAMES[n]][direction]["state"] == "eligible"

    restricted = P.model_copy(update={"max_rank": 20})
    args = data, chosen, QUOTE, RULE, AT, restricted, DEFAULT, {}
    assert choose(*args, trace) == choose(*args)
    assert trace[NAMES[n]][direction]["reason"] == "超过用户波动限制"
    assert trace[NAMES[n]][direction]["state"] == "risk"


def test_actual_scheduler_attributes_all_six(owner, runner):
    client, _, data = owner
    data.update(sample(0, 1))
    # The audit fixture supplies synthetic analysis and market, but the
    # original scheduler executes all six detectors, sizing and publication.
    runner.tick()
    assert set(runner.assessment_trace) == set(NAMES)
    assert runner.assessment_trace[NAMES[0]][1]["state"] == "published"
    assert runner.assessment_trace[NAMES[1]][1]["state"] == "strategy"
    r = client.get("/api/v1/ai/local")
    assert r.status_code == 200, r.text
    sections = {x["id"]: x["text"] for x in r.json()["report"]["sections"]}
    assert "已发布过计划" in sections["strategy:0"]
    assert "15m 回撤区" in sections["strategy:1"]
    assert "确认突破" in sections["strategy:2"]
    assert "区间两侧验证" in sections["strategy:3"]
    assert "已确认背离" in sections["strategy:4"]
    assert "周期同向权重" in sections["strategy:5"]


def test_named_reason_not_copied_to_other_strategies(owner, runner, monkeypatch):
    client, _, _ = owner
    refusal = NAMES[0] + "：量能门槛未通过"
    monkeypatch.setattr(
        runner,
        "summary",
        lambda: dict(ready=True, reasons=[refusal], candidates=[]),
    )
    response = client.get("/api/v1/ai/local")
    sections = {x["id"]: x["text"] for x in response.json()["report"]["sections"]}
    assert refusal in sections["strategy:0"]
    assert all(refusal not in sections[f"strategy:{i}"] for i in range(1, 6))
    assert "尚未评估" in sections["strategy:1"]


def test_data_risk_and_expiry_are_not_detector_rejections(owner, runner, monkeypatch):
    client, _, _ = owner
    monkeypatch.setattr(
        runner.c,
        "status",
        lambda: dict(valid=False, state="stale", session=1),
    )
    response = client.get("/api/v1/ai/local")
    sections = {s["id"]: s["text"] for s in response.json()["report"]["sections"]}
    assert all("行情阻断" in sections[f"strategy:{i}"] for i in range(6))
    first = detect(sample())[0]
    assert (
        strategy_details(NAMES[0], {}, [first], [], None, first["expires"], 15)[0]["state"]
        == "expired"
    )
    assert strategy_details(NAMES[0], {}, [], ["严重风险"], "risk", AT, 0)[0]["state"] == "risk"
    assert (
        strategy_details(NAMES[0], {}, [], ["等复核"], "unassessed", AT, 0)[0]["state"]
        == "unassessed"
    )
