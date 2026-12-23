"""Mutations of the whole served report, not only its backtest metric lines."""

import re
from copy import deepcopy

import pytest
from phase7_report_body import body_event, checked_report_body, digest, load_snapshot
from test_ai_backtest_pipeline import store_study
from test_ai_reports import get, post, until
from test_ai_reports import owner as owner
from test_strategy import runner as runner

from app.ai.provider import MockAIProvider
from app.ai.report import make_report
from app.backtest.jobs import db
from app.strategy.repository import dump


@pytest.fixture
def complete(owner, tmp_path, monkeypatch):
    client, _, _ = owner
    key, _ = store_study(
        tmp_path,
        monkeypatch,
        {"portfolio": [5, -2, 8], "train": [5, -2], "validation": [8], "holdout": []},
    )
    template = get(client, "local?backtest_id=" + key)["report"]
    with db() as conn:
        frozen = load_snapshot(conn, template["snapshot_id"])
        frozen.pop("snapshot_id")
        frozen["risks"] = [
            {"id": 1234, "code": "合成风险核查", "level": 2, "at": frozen["collected_at"]}
        ]
        frozen["active"] = [
            dict(
                id="synthetic-ticket",
                name="合成测试",
                state="待确认",
                expires=frozen["expires_at"],
                condition="合成确认条件",
                plan={"trigger": 47000},
                risk={"status": "待确认"},
                score={"total": 12},
            )
        ]
        kid = digest(frozen)
        frozen["snapshot_id"] = kid
        conn.execute(
            "INSERT INTO ai_snapshot(id,at,expires,body) VALUES(?,?,?,?)",
            (kid, frozen["collected_at"], frozen["expires_at"], dump(frozen)),
        )
        local = make_report(frozen).model_dump(mode="json")
        chosen = [
            section["id"]
            for section in local["sections"]
            if section["id"].startswith(("frame:", "strategy:"))
        ][::-1]
        mock = make_report(frozen, provider="mock", model="mock", order=chosen).model_dump(
            mode="json"
        )
        for item in (local, mock):
            conn.execute(
                "INSERT INTO ai_report(id,snapshot,at,kind,body) VALUES(?,?,?,?,?)",
                (item["report_id"], kid, item["generated_at"], item["provider"], dump(item)),
            )
    return local, mock


def section(report, key):
    return next(item for item in report["sections"] if item["id"] == key)


def alter_line(report, expression, updated):
    target = section(report, "backtest")
    text, count = re.subn(expression, updated, target["text"], count=1)
    assert count == 1 and target["text"] != text, "mutation must alter the selected report"
    target["text"] = text


def replace_field(value, field, replacement):
    assert value.get(field) != replacement, "mutation must change the field"
    value[field] = replacement


def reorder(value, key1, key2):
    ids = [item["id"] for item in value["sections"]]
    a, b = ids.index(key1), ids.index(key2)
    value["sections"][a], value["sections"][b] = value["sections"][b], value["sections"][a]
    value["source_references"][a], value["source_references"][b] = (
        value["source_references"][b],
        value["source_references"][a],
    )


MUTATIONS = [
    ("count", lambda r: alter_line(r, r"(留出段（样本外）[^。]+?；模拟交易 )0", r"\g<1>99")),
    (
        "zero-rate",
        lambda r: alter_line(
            r, r"(留出段（样本外）[^。]+?；胜率（比例）)不可用", r"\g<1>0.9（90%）"
        ),
    ),
    (
        "time-span",
        lambda r: alter_line(r, r"(留出段（样本外）（UTC 毫秒）)\d+", r"\g<1>1780000000000"),
    ),
    (
        "risk-level",
        lambda r: replace_field(
            section(r, "risk"), "text", section(r, "risk")["text"].replace("（2级）", "（4级）")
        ),
    ),
    ("risk-title", lambda r: replace_field(section(r, "risk"), "title", "免责")),
    ("risk-note", lambda r: replace_field(section(r, "risk"), "text", "永远不用检查风险。")),
    ("ticket-status", lambda r: replace_field(section(r, "ticket:0"), "text", "已执行。")),
    ("issuer-source", lambda r: replace_field(section(r, "overview"), "text", "来源其他交易所。")),
    ("time-note", lambda r: replace_field(section(r, "limits"), "text", "没有有效期限。")),
    ("stray-section-key", lambda r: section(r, "risk").update(notes="extra")),
    (
        "extra-section",
        lambda r: r["sections"].append({"id": "extra", "title": "额外", "text": "额外。"}),
    ),
    ("duplicate-section", lambda r: r["sections"].append(deepcopy(section(r, "risk")))),
    ("replace-section-id", lambda r: replace_field(section(r, "risk"), "id", "new")),
    ("missing-section", lambda r: r["sections"].pop()),
    ("empty-section", lambda r: replace_field(section(r, "risk"), "text", "")),
    ("source-reference", lambda r: r["source_references"].__setitem__(0, "extra")),
    (
        "duplicate-reference",
        lambda r: r["source_references"].__setitem__(0, r["source_references"][1]),
    ),
    (
        "wrong-reference-type",
        lambda r: replace_field(r, "source_references", tuple(r["source_references"])),
    ),
    ("wrong-section-type", lambda r: replace_field(r, "sections", tuple(r["sections"]))),
    ("misplaced-risk", lambda r: reorder(r, "risk", "frame:1m")),
    ("unauthorized-frame-ranking", lambda r: reorder(r, "frame:1m", "frame:5m")),
    (
        "illegal-format",
        lambda r: replace_field(section(r, "risk"), "text", "\u200b" + section(r, "risk")["text"]),
    ),
    (
        "interior-space",
        lambda r: replace_field(section(r, "risk"), "text", "现 " + section(r, "risk")["text"]),
    ),
    ("report-id", lambda r: replace_field(r, "report_id", "f" * 64)),
    ("snapshot-id", lambda r: replace_field(r, "snapshot_id", "f" * 64)),
    ("data-time", lambda r: replace_field(r, "data_as_of", r["data_as_of"] - 1)),
    ("expiry", lambda r: replace_field(r, "expires_at", r["expires_at"] + 1)),
    ("served-time", lambda r: replace_field(r, "generated_at", r["generated_at"] + 1)),
    ("bool-as-time", lambda r: replace_field(r, "generated_at", True)),
    ("nonfinite", lambda r: replace_field(r, "expires_at", float("nan"))),
    ("schema", lambda r: replace_field(r, "schema_version", "wrong")),
    ("prompt", lambda r: replace_field(r, "prompt_version", "wrong")),
    ("model", lambda r: replace_field(r, "model", "wrong")),
    ("provider", lambda r: replace_field(r, "provider", "openai")),
    ("verdict", lambda r: replace_field(r, "validation_status", "invalid")),
    ("fallback", lambda r: replace_field(r, "fallback_reason", "wrong")),
    ("extra-metadata", lambda r: r.update(extra=True)),
    ("missing-metadata", lambda r: r.pop("prompt_version")),
]


@pytest.mark.parametrize("version", ("local", "mock"))
@pytest.mark.parametrize("case,mutate", MUTATIONS, ids=[name for name, _ in MUTATIONS])
def test_full_body_mutations_rejected(complete, version, case, mutate):
    local, mock = deepcopy(complete)
    mutate(local if version == "local" else mock)
    with db() as conn, pytest.raises(AssertionError):
        body_event(conn, local, mock)


def test_valid_body_all_sections_and_boundary_whitespace(complete):
    local, mock = complete
    for report in (local, mock):
        assert section(report, "risk")["title"] == "风险与策略状态"
        assert "当前风险：合成风险核查（2级）" in section(report, "risk")["text"]
        ticket = section(report, "ticket:0")["text"]
        assert "生命周期 待确认" in ticket and "合成确认条件" in ticket
        assert "触价不表示真实成交" in ticket
        assert f"分析时间 UTC 毫秒 {report['data_as_of']}" in section(report, "limits")["text"]
        assert f"报告有效期 {report['expires_at']}" in section(report, "limits")["text"]
    with db() as conn:
        result = body_event(conn, local, mock)
        assert result["report_body_contract"] == "frozen-report-body-v1"
        assert result["report_body_local"]["sections"] == len(local["sections"]) >= 20
        spaced = deepcopy(local)
        for item in spaced["sections"]:
            item["title"] = " \t" + item["title"] + "\n"
            item["text"] = "\r\n" + item["text"] + " "
        assert body_event(conn, spaced, mock) == result
        assert (
            checked_report_body(conn, mock, provider="mock", model="mock")
            == result["report_body_mock"]
        )


def test_actual_served_local_mock_reports(owner, tmp_path, monkeypatch):
    client, app, _ = owner
    key, _ = store_study(tmp_path, monkeypatch, {"portfolio": [5, -2], "train": [5, -2]})
    local = get(client, "local?backtest_id=" + key)["report"]
    app.state.ai_provider = MockAIProvider()
    job = post(client, "reports", {"snapshot_id": local["snapshot_id"]})["job"]
    mock = get(client, "reports/" + until(client, job)["report_id"])["report"]
    with db() as conn:
        assert body_event(conn, local, mock)["report_body_local"]["sections"] == len(
            local["sections"]
        )


@pytest.mark.parametrize("bad", ("report-body", "report-row", "snapshot-body", "duplicate-json"))
def test_sqlite_integrity_is_independent_of_api_view(complete, bad):
    local, mock = complete
    with db() as conn:
        if bad == "report-body":
            false_doc = deepcopy(local)
            false_doc["sections"][0]["text"] = "错误数据。"
            conn.execute(
                "UPDATE ai_report SET body=? WHERE id=?", (dump(false_doc), local["report_id"])
            )
        elif bad == "report-row":
            conn.execute("UPDATE ai_report SET at=at+1 WHERE id=?", (local["report_id"],))
        elif bad == "snapshot-body":
            false_snapshot = load_snapshot(conn, local["snapshot_id"])
            false_snapshot["quality"]["direction"] = "伪造"
            conn.execute("DROP TRIGGER ai_snapshot_immutable")
            conn.execute(
                "UPDATE ai_snapshot SET body=? WHERE id=?",
                (dump(false_snapshot), local["snapshot_id"]),
            )
        else:
            malformed = '{"provider":"local",' + dump(local)[1:]
            conn.execute("UPDATE ai_report SET body=? WHERE id=?", (malformed, local["report_id"]))
        with pytest.raises(AssertionError):
            body_event(conn, local, mock)
