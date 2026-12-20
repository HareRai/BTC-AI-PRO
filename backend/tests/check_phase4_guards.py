"""Offline fault reproducer. Run unchanged against either PR #7 code revision."""

import json
import sqlite3
from copy import deepcopy
from types import SimpleNamespace

from test_strategy import AT, P, QUOTE, sample

from app.archive import boundary
from app.strategy.config import DEFAULT, NAMES, specification
from app.strategy.engine import build
from app.strategy.repository import dump, event, records
from app.strategy.service import Scheduler
from app.strategy.signals import admit, detect
from app.strategy.validation import publication

BEFORE = AT - 300000


def window(at, side):
    # A 23:55 signal crossing the next UTC 1h and 4h close within its TTL.
    a = sample(0, side)
    a["as_of"] = at
    for k, f in a["frames"].items():
        end = boundary(k, at)
        shift = end - f["latest_confirmed_candle_time"]
        f.update(
            as_of=at,
            available_at=at,
            latest_confirmed_candle_time=end,
            data_version=f"{k}-{end}",
            input_hash=f"input-{k}-{end}",
        )
        for bar in f["candles"]:
            bar["time"] += shift
        f["indicators"]["time"] += shift
        for ev in f["market_structure"]["breaks"] + f["divergences"]:
            ev["time"] += shift
            ev["confirmed_at"] = at
        for z in f["support_zones"] + f["resistance_zones"]:
            z.update(available_at=at, formed_available_at=at - 1000)
        if k in ("1w", "1d"):
            f["trend"]["direction"] = 0
    assert not admit(a, at)
    return a


def quote(at):
    return dict(QUOTE, time=at, data=dict(QUOTE["data"], time=at))


def probe(side):
    old = window(BEFORE, side)
    signals = detect(old)
    signal = next(x for x in signals if x["name"] == NAMES[0])
    q = quote(BEFORE)
    rule = specification(BEFORE)
    t = build(old, signal, q, rule, BEFORE, P, DEFAULT, {})

    def validate(candidate):
        publication(candidate, signals, old, P, DEFAULT, BEFORE, q, rule)

    validate(t)
    accepted = {}
    for key, value in dict(
        id="0" * 64,
        anchor=1,
        min_volume=0,
        score=dict(t["score"], total=100),
        warnings=[],
        input_hash="0" * 64,
        evidence={},
    ).items():
        altered = deepcopy(t)
        altered[key] = value
        try:
            validate(altered)
            accepted[key] = True
        except ValueError:
            accepted[key] = False
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE strategy_ticket(id,signal,expires,body);
        CREATE TABLE strategy_event(seq INTEGER PRIMARY KEY,ticket,at,state,note);
    """)
    sql = db.execute
    sql(
        "INSERT INTO strategy_ticket VALUES(?,?,?,?)",
        (t["id"], t["signal"], t["expires"], dump(t)),
    )
    event(sql, t["id"], BEFORE, "等待入场", "合成测试")
    s = Scheduler(SimpleNamespace(db=SimpleNamespace(engine=None)))
    s.profile = P
    s.analysis = window(AT, -side)
    s.monitor(sql, AT, True, quote(AT), [], None)
    row = records(sql, AT)[0]
    assert row["snapshot"] == json.loads(dump(t))
    result = dict(
        synthetic=True,
        side=side,
        critical_conflict=s.analysis["critical_conflict"],
        state=row["state"],
        active=len(records(sql, AT, active=True)),
        accepted_tampering=accepted,
    )
    db.close()
    return result


if __name__ == "__main__":
    for direction in (1, -1):
        print(json.dumps(probe(direction), ensure_ascii=False))
