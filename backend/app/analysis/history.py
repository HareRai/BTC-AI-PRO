"""UTC, half-open exchange windows. No retrospective availability inference."""

import json

from ..archive import boundary, now
from ..candle_archive import normalize
from ..market import STEPS, SYMBOL, Invalid


def capture(engine, as_of, intervals, limit):
    # A writer lock orders the read with quarantine/revision commits. Older
    # snapshots stop being usable on any mutation, even between observations.
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql("BEGIN IMMEDIATE")
        clock = now()
        if as_of is not None and not clock - 30 * 86400000 <= as_of <= clock:
            raise Invalid("as_of 超出最近30天或晚于当前时间")
        sql("""INSERT INTO analysis_versions(i,t,state,payload)
              SELECT d.i,d.t,coalesce(a.state,'missing'),a.payload FROM analysis_dirty d
              LEFT JOIN inventory a ON a.i=d.i AND a.t=d.t""")
        sql("DELETE FROM analysis_dirty")
        sql("UPDATE analysis_versions SET seen=? WHERE seen IS NULL AND retired IS NULL", (clock,))
        cutoff = clock if as_of is None else as_of
        result: dict = {}
        for i in intervals:
            end = boundary(i, cutoff)
            query = """SELECT state,payload,seen,t FROM analysis_versions
                WHERE i=? AND t>=? AND t<? AND seen<=? AND (retired IS NULL OR retired>?)
                ORDER BY t"""
            records = sql(query, (i, end - limit * STEPS[i], end, cutoff, cutoff)).fetchall()
            result[i] = []
            for state, payload, seen, t in records:
                if payload is not None and not matches(payload, t):
                    state = "invalid"
                result[i].append((state, payload, seen))
    return clock, cutoff, result


def decode(records):
    rows = []
    for state, payload, seen in records:
        if state != "confirmed":
            raise Invalid({"pending": "待复核", "disputed": "争议K线"}.get(state, "历史缺失"))
        rows.append(dict(json.loads(payload), quality=state, available=seen))
    return rows


def validate(i, rows, cutoff):
    if not rows:
        raise Invalid("无当时可用的确认历史")
    last = None
    for r in rows:
        if (
            r["symbol"] != SYMBOL
            or r["interval"] != i
            or r["source"] != "BingX REST"
            or r["closed"] is not True
            or r["quality"] != "confirmed"
        ):
            raise Invalid("未确认或品种周期不符")
        if (
            r["end"] != r["time"] + STEPS[i]
            or not r["end"] <= r["requested"] <= r["updated"] <= r["available"] <= cutoff
        ):
            raise Invalid("收盘或可用时间异常")
        if last is not None and r["time"] != last:
            raise Invalid("重复或缺失K线")
        n = normalize(r, i, cutoff)
        if n.high > 2 * n.low:
            raise Invalid("价格异常")
        last = r["end"]
    if last != boundary(i, cutoff):
        raise Invalid("最新收盘尚未确认或行情过期")


def matches(payload, t):
    try:
        return json.loads(payload).get("time") == t
    except (ValueError, AttributeError, TypeError):
        return False
