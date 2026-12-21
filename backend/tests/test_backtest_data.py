"""Synthetic full eight-timeframe input. Never a published market sample."""

import gzip
import json
import math
from copy import deepcopy
from decimal import Decimal as D

import pytest
from test_backtest import START, cfg

from app.archive import boundary
from app.backtest.clock import Clock, gate
from app.backtest.data import DAY, MINUTE, SETTLE, Snapshot, aggregate, digest
from app.backtest.download import collect
from app.backtest.metrics import benchmarks, groups, performance
from app.backtest.validation import (
    credibility,
    design,
    grid,
    monte,
    research,
    summarize,
    trial,
    windows,
)
from app.market import STEPS, SYMBOL, Invalid
from app.strategy.config import DEFAULT
from app.strategy.signals import detect


def pages(days=8):
    first = boundary("1w", START) - 14 * DAY
    end = first + days * DAY
    yield dict(symbol=SYMBOL, exchange="BingX", market="swap", end=end, downloaded=end, days=days)
    minutes = {}
    for k, s in STEPS.items():
        data = []
        for t in range(first - 220 * s, boundary(k, end), s):
            price = 50000 + int(120 * math.sin((t // s) / 5))
            vals = (price, price + 80, price - 80, price + 5, 1 + (t // s) % 17)
            if k == "1m":
                minutes[t] = vals
            elif t in minutes:
                vals = aggregate([minutes[j] for j in range(t, t + s, MINUTE)])
            data.append([t, *map(str, vals)])
        yield dict(
            k=k, left=data[0][0], end=end, rows=data, duplicates=0, requested=end, received=end
        )
    yield dict(
        k="funding",
        left=first,
        end=end + 1,
        rows=[[t, "0.0001"] for t in range(first, end + 1, SETTLE)],
        duplicates=0,
        requested=end + 1,
        received=end + 1,
    )
    yield dict(complete=True, finished=end + 2)


def write(path, rows):
    with gzip.open(path, "wt") as out:
        for x in rows:
            out.write(json.dumps(x) + "\n")
    return path


@pytest.fixture(scope="module")
def fixture(tmp_path_factory):
    path = write(tmp_path_factory.mktemp("history") / "bars.gz", pages())
    return path, Snapshot(path, digest(path))


def test_snapshot_and_prefix(fixture):
    path, s = fixture
    start = s.end - 3 * DAY
    assert s.check(start, s.end)["usable"]
    with pytest.raises(Invalid):
        Snapshot(path, "bad")
    with pytest.raises(Invalid):
        s.check(start - 60 * DAY, s.end)

    def past(data, advance=True):
        c = Clock(data, start)
        c.advance(start)
        a = c.analysis()
        assert a["frames"]["4h"]["latest_confirmed_candle_time"] == start
        before = deepcopy(a)
        if not advance:
            return a, detect(a), gate(a, DEFAULT)
        c.advance(start + MINUTE)
        assert c.analysis()["frames"]["4h"]["input_hash"] == a["frames"]["4h"]["input_hash"]
        assert before == a
        with pytest.raises(Invalid):
            c.advance(start)
        return a, detect(a), gate(a, DEFAULT)

    old = past(s)
    copy = deepcopy(s)
    for k in STEPS:
        for t in list(copy.rows[k]):
            if t + STEPS[k] > start:
                copy.rows[k][t] = (D(1),) * 5
    assert old == past(copy, False)
    for k in STEPS:
        copy.rows[k] = {t: v for t, v in copy.rows[k].items() if t + STEPS[k] <= start}
    assert old == past(copy, False)
    copy.rows["1w"].clear()
    with pytest.raises(Invalid):
        Clock(copy, start)


def test_fail_closed(tmp_path):
    rows = list(pages())

    def reject(data):
        f = write(tmp_path / "bad", data)
        with pytest.raises(Invalid):
            Snapshot(f, digest(f))

    reject(rows[:-1])
    reject([dict(rows[0], market="spot"), *rows[1:]])
    reject([rows[0], dict(rows[1], requested=0), *rows[2:]])
    reject([rows[0], dict(rows[1], rows=rows[1]["rows"][::-1]), *rows[2:]])
    reject([*rows[:-2], dict(rows[-2], rows=[[rows[-2]["left"], "NaN"]]), rows[-1]])
    rows[2]["rows"][-1][2] = "60000"
    reject(rows)
    rows[1]["rows"][0][2] = "150000"
    reject(rows)


def test_walk_forward_and_search(fixture):
    _, s = fixture
    c = cfg(
        start=s.end - 6 * DAY, end=s.end, cadence="1d", train=2, test=1, stride=1, expanding=True
    )
    folds = list(windows(c))
    assert len(folds) == 4 and folds[0][0] == folds[-1][0]
    assert all(y[1] >= x[2] for x, y in zip(folds, folds[1:]))
    assert list(grid(c)) == [D(".5"), D("1"), D("1.5")]
    for k, n in (
        ("rsi", 14),
        ("minutes", 8),
        ("rvol", 1),
        ("targets", 1),
        ("score", 70),
        ("buffer", 0.4),
    ):
        assert trial(c.model_copy(update={"parameter": k}), D(str(n)), k).label == k
    items = research(s, c, lambda *a: None)
    val = summarize(items)
    b = items[0]
    m, days, months = performance(b)
    assert len(days) == 6 and months and len(val["walk"]) == 4
    assert len(val["correlation"]) == 15
    assert val["table"]["train"]["end"] == val["table"]["validation"]["start"]
    assert val["holdout"]["start"] == val["table"]["validation"]["end"]
    assert benchmarks(b, s)["perpetual"] and groups(b)["side"]
    assert credibility(m, val, groups(b)["regime"], True)["status"] == "样本不足"
    assert len(design(cfg(research=False))) == 1
    assert monte([], c)["reason"]
    values = [dict(net=v) for v in [1, 2, 3, -2, -5]]
    sims = monte(values, c)
    assert sims == monte(values, c) and len(sims["shuffle"]["drawdown"]) == 5
    assert sims["shuffle"]["returns"][0] == sims["shuffle"]["returns"][-1]
    for change in [
        dict(start=1),
        dict(test=2, stride=1),
        dict(grid=(1, 100, 1)),
        dict(split=(START, START)),
    ]:
        with pytest.raises(ValueError):
            cfg(**change)


def test_downloader():
    import io

    class Offline:
        def get(self, name, _timing, **kw):
            _timing.update(requested=START + 1, received=START + 2)
            if name == "fundingRate":
                return [dict(symbol=SYMBOL, fundingTime=START, fundingRate="0.01")]
            raise Invalid("empty")

    out = io.StringIO()
    collect(Offline(), out, START, 1)
    assert "unavailable" in out.getvalue() and "complete" in out.getvalue()


def test_insufficient_warmup_and_cost_scenarios(fixture):
    from app.backtest.report import result

    _, data = fixture
    s = deepcopy(data)
    study = cfg(start=s.end - 12 * MINUTE, end=s.end, research=False)
    del s.rates[s.end]
    report, _ = result(s, study)
    assert report["metrics"]["missing_funding"] == 1
    assert report["credibility"]["status"] == "数据不完整"
    assert report["benchmarks"]["perpetual"] is None
    assert report["quality"]["missing_settlements"] == 1
    del s.rows["4h"][s.end - STEPS["4h"] * 150]
    with pytest.raises(Invalid):
        result(s, study)


def test_monitor_rejects_lookahead_structure_and_protects_prior_order():
    from test_backtest import history

    from app.backtest.replay import Replay

    a = history(0, 1)
    at = a["as_of"]
    before = deepcopy(a)
    replay = Replay(cfg())
    replay.decide(a, D(50000), detect(a), None)
    assert len(replay.orders) == 1
    ticket = deepcopy(replay.orders[0]["ticket"])
    assert ticket["signal"] <= ticket["created"] == at
    a["frames"]["15m"]["market_structure"].setdefault("pivots", []).append(
        dict(time=at - MINUTE * 15, confirmed_at=at + 1)
    )
    assert gate(a, DEFAULT) and gate(before, DEFAULT) is None
    assert ticket == replay.orders[0]["ticket"] and not replay.book.positions


def test_quarantine_keeps_suffix_unchanged_and_rejects_conflicted_windows(tmp_path):
    from audit_history5 import quarantine

    rows = list(pages(15))
    first = rows[0]["end"] - 15 * DAY
    hourly = next(page for page in rows if page.get("k") == "1h")
    bad = next(bar for bar in hourly["rows"] if bar[0] == first)
    bad[2] = "60000"
    source = write(tmp_path / "original.gz", rows)
    original = digest(source)
    with pytest.raises(Invalid, match="1h aggregation"):
        Snapshot(source, original)
    out = tmp_path / "safe.gz"
    with pytest.raises(Invalid, match="digest"):
        quarantine(source, "wrong", out)
    report = quarantine(source, original, out)
    assert digest(source) == original and report["cutoff"] == first + 3600000
    assert [x["period"] for x in report["conflicts"]] == ["1h"]
    safe = Snapshot(out, digest(out))
    for k in report["quarantined"]:
        assert min(safe.rows[k]) >= report["cutoff"]
    with pytest.raises(Invalid):
        safe.check(first, safe.end)
    assert safe.header["parent"] == original
    assert safe.check(safe.end - DAY, safe.end)["usable"]
    assert safe.rows["1m"][safe.end - MINUTE] == tuple(map(D, rows[1]["rows"][-1][1:]))
    other = tmp_path / "again.gz"
    assert quarantine(source, original, other) == report
    assert digest(other) == digest(out)
