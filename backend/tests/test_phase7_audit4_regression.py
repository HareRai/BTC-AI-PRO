"""Fourth independent audit data, replayed as a no-network, synthetic regression suite.

There are 305 scoped/identity mutations on newly generated reports plus seven on an
immutable production evidence fixture copied into test storage. No test edits the ZIP.
"""

import hashlib
import json
import re
import zipfile
from copy import deepcopy
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

import check_phase7
import pytest
from check_phase7 import metric_event, reported_cohorts, stored_cohorts
from phase7_body_oracle import verify_backtest_body
from phase7_metric_verify import checked_metric_event
from test_ai_reports import get, post, until
from test_ai_reports import owner as owner
from test_backtest import cfg
from test_strategy import AT
from test_strategy import runner as runner

from app.ai import api
from app.ai.provider import MockAIProvider
from app.backtest import jobs
from app.backtest.metrics import performance
from app.backtest.validation import design, summarize
from app.monitor.store import transaction

A = ("18.71", "0.19", "0.11", "-0.09", "3.1")
B = ("-2.41", "0.17", "0.12", "0.08", "4.9")
C = ("3.53", "0.13", "0.20", "-0.11", "2.3")
D0 = ("0.37", "0.12", "0.17", "0.08", "5.3")  # exact zero
E = ("-7.33", "0.21", "0.05", "0.04", "2.7")
Z1 = ("1.55", "0.35", "0.10", "0.10", "2")  # +1
Z2 = ("-0.25", "0.40", "0.20", "0.15", "1")  # -1
CASES = {
    "positive": {
        "portfolio": [A, B, C, D0],
        "train": [A, C, D0],
        "validation": [B, E],
        "holdout": [A, B, B, D0, E],
    },
    "negative": {
        "portfolio": [B, E, C],
        "train": [B, E, D0],
        "validation": [D0],
        "holdout": [A, C, B],
    },
    "zero-traded": {"portfolio": [Z1, Z2], "train": [Z2], "validation": [Z1], "holdout": []},
    "no-trade": {"portfolio": [], "train": [], "validation": [], "holdout": []},
}
MONEY = {"net": "USDT", "fees": "USDT", "slippage": "USDT", "funding": "USDT"}
UNITS = MONEY | {
    "trades": "笔",
    "wins": "笔",
    "losses": "笔",
    "return_rate": "比例",
    "drawdown": "比例",
    "win_rate": "比例",
    "payoff": "倍",
    "profit_factor": "倍",
    "avg_r": "R",
    "missing_funding": "次",
}


def balances(rows, capital, missing):
    raw = [tuple(F(v) for v in trade) for trade in rows]
    realized = [gross - fee - slip - fund for gross, fee, slip, fund, _ in raw]
    winner = [x for x in realized if x > 0]
    loser = [-x for x in realized if x < 0]
    balance = F(capital)
    peak = balance
    worst = F(0)
    for change in realized:
        balance += change
        peak = max(peak, balance)
        worst = max(worst, (peak - balance) / peak)
    return dict(
        trades=len(realized),
        wins=len(winner),
        losses=len(loser),
        return_rate=(balance - F(capital)) / F(capital),
        drawdown=worst,
        win_rate=F(len(winner), len(realized)) if realized else None,
        net=sum(realized),
        payoff=F(sum(winner) * len(loser), sum(loser) * len(winner)) if winner and loser else None,
        profit_factor=F(sum(winner), sum(loser)) if loser else None,
        avg_r=sum(x / row[-1] for x, row in zip(realized, raw, strict=True)) / len(realized)
        if realized
        else None,
        fees=sum(row[1] for row in raw),
        slippage=sum(row[2] for row in raw),
        funding=sum(row[3] for row in raw),
        missing_funding=missing,
    )


def place(replay, rows, missing):
    pos = replay.book
    start = replay.cfg.start
    pos.balance = pos.initial
    replay.missing_funding = missing
    replay.curve = [{"at": start, "equity": pos.balance}]
    for j, r in enumerate(rows, 1):
        gain, fee, slip, funding, risk = map(D, r)
        cash = gain - (fee + slip + funding)
        at = start + j * 60_000
        pos.trades.append(
            dict(
                net=cash,
                gross=gain,
                fees=fee,
                slippage=slip,
                funding=funding,
                cost=fee + slip + funding,
                r=cash / risk,
                closed=at,
                entered=at - 1,
                ambiguous=False,
            )
        )
        pos.balance += cash
        replay.curve.append(dict(at=at, equity=pos.balance))
    replay.curve.append(dict(at=replay.cfg.end, equity=pos.balance))


def compare(data, want):
    for k, v in want.items():
        actual = data[k]
        if v is None:
            assert actual is None, (k, actual)
        elif k in MONEY or k in ("trades", "wins", "losses", "missing_funding", "windows"):
            assert F(str(actual)) == v, (k, actual, v)
        else:
            assert float(actual) == pytest.approx(float(v), abs=1e-15, rel=1e-14), (k, actual, v)


def extract(report, scope):
    rendered = next(s["text"] for s in report["sections"] if s["id"] == "backtest")
    (line,) = [s for s in rendered.split("。") if s.startswith("指标明细[" + scope + "]")]
    result = {}
    for part in line.split("；")[1:]:
        match = re.fullmatch(r"([a-z_]+) .+（([^（）]+)）=(.+)", part)
        key, unit, value = match.groups()
        assert key not in result
        assert unit == (UNITS | {"windows": "个"})[key]
        result[key] = None if value == "不可用" else value
    return result


def assemble(case, trial, tmp_path, monkeypatch, owner):
    client, app, _ = owner
    c = cfg(start=AT - 4000 - 90 * 86_400_000, end=AT - 4000, research=True)
    books = design(c)
    walk_ref = []
    for b in books:
        missing = int(b.label == "holdout" and bool(trial[b.label]))
        entries = trial.get(b.label, [])
        if b.label.startswith("walk/") and b.label.endswith("/test"):
            entries = []
            if not walk_ref:
                if case == "positive":
                    entries = [C, E, Z1]
                elif case in BOUNDARY_CASES:
                    entries = trial["portfolio"]
            walk_ref.append(balances(entries, c.profile.capital, 0))
        place(b, entries, missing)
    m, *_ = performance(books[0])
    raw = dict(config=c.model_dump(mode="json"), metrics=m, validation=summarize(books))
    archive = tmp_path / "audit-only-history"
    archive.touch()
    monkeypatch.setenv("BTC_HISTORY", str(archive))
    monkeypatch.setenv("BTC_HISTORY_SHA256", "1" * 64)
    monkeypatch.setenv("BTC_GIT_SHA", "2" * 40)
    run = jobs.enqueue(c)
    jobs.store(run, raw, {"trades": books[0].book.trades})
    storage = app.state.strategies.db
    storage.engine.dispose()
    api.create_state(app, storage)
    saved = jobs.fetch(run)["report"]
    ev_route = client.get("/api/v1/backtests/" + run + "/metrics")
    val = client.get("/api/v1/backtests/" + run + "/validation")
    assert ev_route.status_code == 200 and val.status_code == 200
    assert val.json()["data"] == saved["validation"]
    assert ev_route.json()["data"] == saved["metrics"]
    local = get(client, "local?backtest_id=" + run)["report"]
    app.state.ai_provider = MockAIProvider()
    job = post(client, "reports", {"snapshot_id": local["snapshot_id"]})["job"]
    mock = get(client, "reports/" + until(client, job)["report_id"])["report"]
    assert mock["provider"] == "mock"
    cohorts = stored_cohorts(run)
    assert reported_cohorts(local) == reported_cohorts(mock) == cohorts
    with transaction(storage, False) as db:
        snap = api.saved_snapshot(db, local["snapshot_id"])
    expected = {}
    for scope in ["full", "train", "validation", "holdout"]:
        key = "portfolio" if scope == "full" else scope
        expected[scope] = balances(
            trial[key], c.profile.capital, int(scope == "holdout" and bool(trial[key]))
        )
    if walk_ref:
        wins = sum(v["wins"] for v in walk_ref)
        trades = sum(v["trades"] for v in walk_ref)
        expected["rolling"] = dict(
            windows=len(walk_ref),
            wins=wins,
            trades=trades,
            return_rate=sum(v["return_rate"] for v in walk_ref) / len(walk_ref),
            win_rate=F(wins, trades) if trades else None,
        )
    return (
        case,
        saved,
        local,
        mock,
        snap,
        expected,
        metric_event(run, local, mock, cohorts),
        cohorts,
    )


@pytest.fixture(params=list(CASES))
def assembled(request, tmp_path, monkeypatch, owner):
    args = assemble(request.param, CASES[request.param], tmp_path, monkeypatch, owner)
    return args[:-1]


def test_full_storage_api_snapshot_two_reports(assembled):
    case, saved, local, mock, snap, expected, e = assembled
    for scope, want in expected.items():
        if scope == "full":
            raw = dict(saved["metrics"]) | {
                "return_rate": saved["metrics"]["total_return"],
                "drawdown": saved["metrics"]["max_drawdown"],
            }
            compare(raw, want)
        elif scope != "rolling":
            compare(saved["validation"]["table"][scope], want)
        local_values = extract(local, scope)
        mock_values = extract(mock, scope)
        assert local_values == mock_values == snap["backtest"]["numeric_metrics"][scope]
        compare(local_values, want)
    assert checked_metric_event(e) == sum(map(len, expected.values()))
    print(
        "APP",
        case,
        json.dumps({scope: extract(local, scope) for scope in expected}, ensure_ascii=False),
    )


def replace_detail(text, scope, key, value):
    items = text.split("。")
    idx = [n for n, s in enumerate(items) if s.startswith(f"指标明细[{scope}]；")]
    assert len(idx) == 1
    cells = items[idx[0]].split("；")
    hit = [i for i, v in enumerate(cells) if v.startswith(key + " ")]
    assert len(hit) == 1
    i = hit[0]
    old = cells[i].split("=", 1)[1]
    assert old != value or value is None
    if value is None:
        del cells[i]
    else:
        cells[i] = cells[i].split("=", 1)[0] + "=" + value
    items[idx[0]] = "；".join(cells)
    return "。".join(items)


def test_mutations_on_actual_reports(assembled):
    case, _, _, _, _, expected, e = assembled
    assert checked_metric_event(e) == sum(map(len, expected.values()))
    names = []
    failures = []
    total = 0
    for scope, wanted in expected.items():
        for k, v in wanted.items():
            trial = deepcopy(e)
            trial["metric_local_text"] = replace_detail(
                trial["metric_local_text"], scope, k, "991.0123"
            )
            label = f"{scope}.{k}"
            total += 1
            try:
                checked_metric_event(trial)
            except AssertionError:
                names.append(label)
            else:
                failures.append(label)
    extras = {
        "missing required": ("full", "net", None),
        "positive change sign": ("full", "net", "-100.23"),
        "NaN": ("full", "net", "NaN"),
        "Infinity": ("full", "payoff", "Infinity"),
        "zero to unavailable": (
            ("validation" if case == "positive" else "train" if case == "zero-traded" else "full"),
            "win_rate",
            "不可用",
        ),
        "rounding": ("full", "net", "0.1234567"),
        "fraction percent scaled": ("full", "win_rate", "40"),
    }
    for name, (scope, k, v) in extras.items():
        actual = extract({"sections": [{"id": "backtest", "text": e["metric_local_text"]}]}, scope)[
            k
        ]
        if v == "不可用" and actual is None:
            continue
        trial = deepcopy(e)
        trial["metric_local_text"] = replace_detail(trial["metric_local_text"], scope, k, v)
        total += 1
        try:
            checked_metric_event(trial)
        except AssertionError:
            names.append(name)
        else:
            failures.append(name)
    for name in [
        "unit changed",
        "snapshot mismatch",
        "report version",
        "both reports changed",
        "both reports and evidence changed",
        "sample-in/out swapped",
        "full vs sample swapped",
        "valid number removed",
        "report zero or missing made available",
    ]:
        trial = deepcopy(e)
        if name == "unit changed":
            trial["metric_local_text"] = trial["metric_local_text"].replace(
                "净收益（USDT）", "净收益（比例）", 1
            )
        elif name == "snapshot mismatch":
            trial["metric_mock_snapshot_id"] = "e" * 64
        elif name == "report version":
            trial["metric_schema_versions"][0] = "ai-report-0"
        elif name in ["both reports changed", "both reports and evidence changed"]:
            for attr in ("metric_local_text", "metric_mock_text"):
                trial[attr] = replace_detail(trial[attr], "full", "net", "101.2")
            if name.endswith("evidence changed"):
                trial["metric_snapshot_projection"]["full"]["net"] = "101.2"
        elif name in ["sample-in/out swapped", "full vs sample swapped"]:
            left, right = ("train", "holdout") if name.startswith("sample") else ("full", "train")
            if extract(
                {"sections": [{"id": "backtest", "text": trial["metric_local_text"]}]}, left
            ) == extract(
                {"sections": [{"id": "backtest", "text": trial["metric_local_text"]}]}, right
            ):
                continue
            trial["metric_local_text"] = (
                trial["metric_local_text"]
                .replace(f"指标明细[{left}]", "XX", 1)
                .replace(f"指标明细[{right}]", f"指标明细[{left}]", 1)
                .replace("XX", f"指标明细[{right}]", 1)
            )
        elif name == "valid number removed":
            trial["metric_local_text"] = replace_detail(
                trial["metric_local_text"], "full", "net", "不可用"
            )
        else:
            trial["metric_local_text"] = replace_detail(
                trial["metric_local_text"], "full", "payoff", "12.31"
            )
        total += 1
        try:
            checked_metric_event(trial)
        except AssertionError:
            names.append(name)
        else:
            failures.append(name)
    print(
        "MUTATIONS", case, total, len(names), len(failures), json.dumps(names), json.dumps(failures)
    )
    assert not failures
    assert total == (74 if case == "no-trade" else 77)


# Distinct from the 312 original audit mutations: focused financial edge cases.
SINGLE_LOSS = ("-11.19", "0.41", "0.09", "-0.02", "6.5")
SINGLE_WIN = ("8.97", "0.27", "0.10", "0.05", "2.1")
BOUNDARY_CASES = {
    "all-winners": dict(portfolio=[A, C, Z1], train=[A, C], validation=[Z1], holdout=[]),
    "single-loss": dict(portfolio=[SINGLE_LOSS], train=[], validation=[], holdout=[SINGLE_LOSS]),
    "single-win": dict(portfolio=[SINGLE_WIN], train=[], validation=[], holdout=[SINGLE_WIN]),
}


@pytest.mark.parametrize("case", BOUNDARY_CASES)
def test_visible_body_and_independent_financial_boundaries(case, tmp_path, monkeypatch, owner):
    _, _, local, mock, snap, expected, e, cohorts = assemble(
        case, BOUNDARY_CASES[case], tmp_path, monkeypatch, owner
    )
    assert checked_metric_event(e) == 61
    check_phase7.verify_body_proof(e)
    wrong = deepcopy(e)
    wrong["metric_mock_text"] += "虚构数据。"
    with pytest.raises(AssertionError):
        check_phase7.verify_body_proof(wrong)
    for provider, report in (("local", local), ("mock", mock)):
        verify_backtest_body(e[f"metric_{provider}_text"], e["metric_source"], cohorts, provider)
        for scope, want in expected.items():
            detail = extract(report, scope)
            assert detail == snap["backtest"]["numeric_metrics"][scope]
            compare(detail, want)
    assert expected["full"]["payoff"] is None and expected["full"]["trades"] > 0
    assert expected["full"]["win_rate"] == (0 if case == "single-loss" else 1)
    assert expected["full"]["profit_factor"] == (0 if case == "single-loss" else None)
    print("BOUNDARY", case, json.dumps(extract(local, "full"), ensure_ascii=False))


ORIGINAL_FIXTURE_SHA = "d8f5be947baa418ed5aa24f53c78a765c3fa6b4d57b219b86c07047032d9025c"
ORIGINAL_SOAK_COMMIT = "f3a76b63c9c6c2dba0bcb9d24108f91988282df7"
RAW_SOAK_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs/acceptance/evidence/v07/metric-completeness/continuous-v3-original.zip"
)
AUDIT_FOUR_CORRUPTIONS = {
    "summary-count": (r"(模拟交易 )0；总收益率", r"\g<1>99；总收益率"),
    "summary-zero-trade-win-rate": (
        r"；胜率（比例）不可用",
        "；胜率（比例）0.9（90%）",
    ),
    "summary-time-span": (r"（UTC 毫秒）\d+–\d+", "（UTC 毫秒）1–2"),
    "summary-return": (r"总收益率（比例）0\.0", "总收益率（比例）0.99"),
    "summary-drawdown": (r"最大回撤（比例）0\.0", "最大回撤（比例）0.99"),
    "detail-net": (r"净收益（USDT）=0；", "净收益（USDT）=12；"),
    "detail-payoff": (r"平均盈亏比（倍）=不可用；", "平均盈亏比（倍）=123；"),
}


@pytest.fixture(scope="module")
def original_soak():
    assert hashlib.sha256(RAW_SOAK_PATH.read_bytes()).hexdigest() == ORIGINAL_FIXTURE_SHA
    with zipfile.ZipFile(RAW_SOAK_PATH) as archive:
        assert archive.testzip() is None
        telemetry = archive.read("soak.jsonl")
    rows = [json.loads(line) for line in telemetry.splitlines()]
    assert rows[0]["commit"] == ORIGINAL_SOAK_COMMIT
    return telemetry, rows


@pytest.fixture
def replay_copy(original_soak, monkeypatch, tmp_path, capsys):
    telemetry, rows = original_soak
    copy = tmp_path / "replay-copy.jsonl"
    copy.write_bytes(telemetry)
    # This is a validator regression against the immutable old fixture. The
    # checkout manifest is deliberately substituted *in the test* so it does
    # not prevent reaching the comparisons through verify(); this is not a
    # source-provenance test and does not re-label archived or current evidence.
    monkeypatch.setattr(check_phase7, "hashes", lambda: rows[0]["sha"])
    # Each negative gets an untouched positive control under the same verifier.
    check_phase7.verify(copy, ORIGINAL_SOAK_COMMIT)
    summary = json.loads(capsys.readouterr().out)
    assert summary["replay_numeric_metrics_per_provider"] == 1344
    assert summary["replay_cohort_nonzero_batches"]["full"] == 0
    return deepcopy(rows), copy


@pytest.mark.parametrize("case", AUDIT_FOUR_CORRUPTIONS)
def test_complete_soak_verifier_rejects_actual_report_mutations(replay_copy, case):
    rows, file = replay_copy
    report = next(row for row in rows if row["event"] == "replay_report")
    pattern, replacement = AUDIT_FOUR_CORRUPTIONS[case]
    for provider in ("local", "mock"):
        column = f"metric_{provider}_text"
        original = report[column]
        report[column], changed = re.subn(pattern, replacement, original, count=1)
        assert changed == 1 and original != report[column], case
    # The pre-parsed summaries and detailed data stay as-is for summary cases:
    # replacing visible text must not pass by checking only duplicate fields.
    file.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    with pytest.raises(AssertionError):
        check_phase7.verify(file, ORIGINAL_SOAK_COMMIT)
