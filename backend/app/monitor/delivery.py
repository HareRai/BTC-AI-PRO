"""The durable inbox is the only server-side transport. No device receipt inference."""

import random
from datetime import datetime
from time import monotonic
from zoneinfo import ZoneInfo

from .store import preferences, schedule, transaction

LIMIT = 4
LEASE = 10000


def allowed(p, at, category, level, score):
    if not p.enabled or not getattr(p, category):
        return False
    if level == 4 and p.critical:
        return True
    if level < p.minimum or (
        category in {"signal", "strategy"} and p.score and (score is None or score < p.score)
    ):
        return False
    t = datetime.fromtimestamp(at / 1000, ZoneInfo(p.zone))
    return (t.hour * 60 + t.minute - p.start) % 1440 >= (p.end - p.start) % 1440


def enqueue(
    sql,
    identity,
    category,
    topic,
    title,
    level,
    at,
    *,
    target=None,
    score=None,
    expires=None,
    original=None,
):
    p = preferences(sql)
    state = "pending"
    if not allowed(p, at, category, level, score) or (
        original and not allowed(original, at, category, level, score)
    ):
        state = "cancelled"
    wait = max(p.cooldown, schedule(sql).signal_cooldown if category == "signal" else 0)
    if (
        level < 4
        and sql(
            """SELECT 1 FROM delivery WHERE topic=? AND created>? AND state NOT IN ('cancelled','expired','failed') LIMIT 1""",
            (topic, at - wait * 1000),
        ).first()
    ):
        state = "cancelled"
    sql(
        """INSERT INTO delivery(identity,category,topic,title,level,score,target,created,expires,state,due)
    VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(identity) DO NOTHING""",
        (
            identity,
            category,
            topic,
            title,
            level,
            score,
            target,
            at,
            expires or at + 3600000,
            state,
            at,
        ),
    )


def claim(engine, at):
    with transaction(engine) as sql:
        sql(
            "UPDATE delivery SET state='expired' WHERE state IN ('pending','sending') AND expires<=?",
            (at,),
        )
        sql(
            """UPDATE delivery SET state=CASE WHEN tries>=? THEN 'failed' ELSE 'pending' END, reason='LeaseTimeout'
        WHERE state='sending' AND due<=?""",
            (LIMIT, at),
        )
        jobs = (
            sql(
                """SELECT * FROM delivery WHERE state='pending' AND due<=?
              ORDER BY level DESC,id LIMIT 32""",
                (at,),
            )
            .mappings()
            .all()
        )
        for row in jobs:
            sql(
                "UPDATE delivery SET state='sending',tries=tries+1,due=? WHERE id=?",
                (at + LEASE, row.id),
            )
            sql(
                "INSERT INTO delivery_attempt(message,at,state) VALUES(?,?,'sending')", (row.id, at)
            )
        return jobs


def dispatch(engine, at, probe=None):
    # Claim in a separate transaction. Only the current lease may expose an inbox row.
    started = monotonic()
    jobs = claim(engine, at)
    if not jobs:
        return
    with transaction(engine) as sql:
        p = preferences(sql)
        for r in jobs:
            reason = None
            state = "server_sent"
            try:
                if probe:
                    probe(r.id)
                if monotonic() - started >= 3:
                    raise TimeoutError
            except Exception as exc:
                state = "failed" if r.tries + 1 >= LIMIT else "pending"
                reason = type(exc).__name__
            stamp = at + int((monotonic() - started) * 1000)
            if r.expires <= stamp:
                state = "expired"
            elif not allowed(p, stamp, r.category, r.level, r.score):
                state = "cancelled"
            due = stamp + int(1000 * (2**r.tries + random.random()))
            updated = sql(
                """UPDATE delivery SET state=?,sent=?,reason=?,due=?
                WHERE id=? AND state='sending' AND tries=? AND due=?""",
                (
                    state,
                    stamp if state == "server_sent" else None,
                    reason,
                    due,
                    r.id,
                    r.tries + 1,
                    at + LEASE,
                ),
            )
            if updated.rowcount:
                sql(
                    "INSERT INTO delivery_attempt(message,at,state,reason) VALUES(?,?,?,?)",
                    (r.id, stamp, state, reason),
                )
