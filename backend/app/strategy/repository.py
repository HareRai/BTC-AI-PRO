"""Use only on a private, single-owner SQLite volume."""

import json
from decimal import Decimal as D

from .lifecycle import TERMINAL


def dump(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, allow_nan=False, default=str, separators=(",", ":")
    )


def watermark(sql):
    return (
        sql("""SELECT coalesce(max(id),0), NOT EXISTS(SELECT 1 FROM analysis_dirty),
        coalesce((SELECT max(id) FROM analysis_versions WHERE retired IS NOT NULL),0),
        (SELECT count(*) FROM analysis_versions WHERE retired IS NOT NULL)
        FROM analysis_versions""")
        .one()
        ._tuple()
    )


def event(sql, key, at, state, note):
    sql("INSERT INTO strategy_event(ticket,at,state,note) VALUES(?,?,?,?)", (key, at, state, note))


def records(sql, at, before=2**62, limit=20, key=None, active=False):
    where = "t.signal<?"
    args: list = [before]
    if key:
        where += " AND t.id=?"
        args.append(key)
    if active:
        where += " AND e.state NOT IN (" + ",".join("?" * len(TERMINAL)) + ")"
        args.extend(TERMINAL)
    rows = sql(
        f"""SELECT t.body,e.state,e.at,e.note FROM strategy_ticket t JOIN strategy_event e
    ON e.seq=(SELECT max(seq) FROM strategy_event WHERE ticket=t.id)
    WHERE {where} ORDER BY t.signal DESC LIMIT ?""",
        (*args, limit),
    )
    return [
        dict(
            snapshot=json.loads(body),
            state=state if state in TERMINAL or at < json.loads(body)["expires"] else "已过期",
            last=state,
            updated=stamp,
            note=note,
        )
        for body, state, stamp, note in rows
    ]


def publish(sql, t, active, profile, at):
    if (
        t["expires"] <= at
        or sql("SELECT 1 FROM strategy_ticket WHERE signal=?", (t["signal"],)).first()
    ):
        return "重复或过期信号"
    if len(active) >= profile.max_active:
        return "有效策略数量限制"
    total = D(0)
    nominal = D(0)
    for row in active:
        old = row["snapshot"]
        if old["side"] != t["side"] or max(D(old["plan"]["low"]), t["plan"]["low"]) <= min(
            D(old["plan"]["high"]), t["plan"]["high"]
        ):
            return "方向冲突或区间重合"
        total += D(old["risk"]["stop_loss"])
        nominal += D(old["risk"]["notional"])
    if total + t["risk"]["stop_loss"] > profile.budget or nominal + t["risk"]["notional"] > min(
        profile.notional, profile.capital * profile.leverage
    ):
        return "相关计划累计超限"
    sql(
        "INSERT INTO strategy_ticket VALUES(?,?,?,?)",
        (t["id"], t["signal"], t["expires"], dump(dict(t, published=at))),
    )
    event(sql, t["id"], at, "等待入场", "发布原始快照，尚未成交")
    return None
