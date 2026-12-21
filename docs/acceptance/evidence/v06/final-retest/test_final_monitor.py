"""Deterministic supplemental checks against unmodified production monitor paths."""

from dataclasses import asdict

import pytest
from test_strategy import AT, QUOTE, sample
from test_strategy import runner as runner

from app.monitor.journal import decision
from app.monitor.service import Monitor
from app.monitor.store import Preferences, put, transaction


@pytest.mark.parametrize(
    "case,stamp,state,conn,valid",
    [
        ("arrival", AT + 1, "live", "connected", True),
        ("future", AT + 60_000, "live", "connected", True),
        ("expired", AT - 60_000, "stale", "connected", True),
        ("missing", None, "unavailable", "connected", False),
        ("disconnect", AT, "live", "reconnecting", False),
    ],
)
def test_monitor_and_admission(runner, monkeypatch, case, stamp, state, conn, valid):
    c = runner.c
    s = Monitor(c)
    s.contract = runner.contract
    s.engine.run = lambda *args, **kw: sample()
    s.configure(runner.profile)
    at = AT + 3
    seq = iter([AT, at, at, at, at, at])
    monkeypatch.setattr("app.monitor.service.now", lambda: next(seq))
    monkeypatch.setattr("app.strategy.service.now", lambda: at)
    with transaction(s.db) as sql:
        put(
            sql,
            "preferences",
            Preferences(
                start=0, end=0, enabled=True, system=True, cooldown=0
            ).model_dump(),
        )

    def quote(k):
        if k == "premiumIndex":
            return dict(
                state="live",
                time=at,
                data=dict(
                    markPrice="50000",
                    indexPrice="50000",
                    lastFundingRate="0.00005",
                    nextFundingTime=AT + 3_600_000,
                ),
            )
        if k != "price":
            return dict(state="live", time=at, data=None)
        if stamp is None:
            return dict(source="BingX WS", state=state, data=None)
        return {
            **QUOTE,
            "state": state,
            "time": stamp,
            "data": {**QUOTE["data"], "time": stamp},
        }

    health = dict(
        valid=valid,
        session=1,
        asOf=AT + 2,
        state="live" if valid else "recovering",
        connection=conn,
    )
    monkeypatch.setattr(c, "status", lambda: dict(health))
    monkeypatch.setattr(c, "item", quote)

    def rows():
        with transaction(s.db, False) as sql:
            return [
                tuple(row)
                for row in sql(
                    "SELECT code,level,at,recovered FROM monitor_risk ORDER BY id"
                )
            ]

    s.observe_feed()
    expected = (
        []
        if case == "arrival"
        else [
            (
                "行情连接中断" if case == "disconnect" else "行情过期或不可用",
                4,
                at,
                None,
            )
        ]
    )
    observed = rows()
    print(
        f"{case}: read={AT}; health={AT + 2}; price={stamp}; evaluate={at}; "
        f"expected={expected}; actual={observed}; freshness={asdict(s.p)['freshness']}"
    )
    assert observed == expected
    s.tick(journal=decision)
    if case != "arrival":
        assert not s.summary()["ready"], s.summary()
        s.observe_feed()
        assert rows() == expected
        with transaction(s.db, False) as sql:
            attempts = sql(
                "SELECT count(*) FROM delivery WHERE identity LIKE 'risk:%' AND state='server_sent'"
            ).scalar()
            assert attempts == 1
        health.update(valid=True, state="live", connection="connected", asOf=at)
        monkeypatch.setattr(c, "item", lambda k: QUOTE if k == "price" else quote(k))
        s.observe_feed()
        recovered = rows()
        assert recovered == [(expected[0][0], 4, at, at)]
        with transaction(s.db, False) as sql:
            restore = sql(
                "SELECT count(*) FROM delivery WHERE identity LIKE 'restore:%' AND state='server_sent'"
            ).scalar()
            assert restore == 1
        print(
            f"{case}: blocked publish; risk notifications=1; recovered={recovered}; restore=1"
        )
    else:
        assert s.summary()["ready"]
        assert s.stats["watch_new_live_quotes"] == 1
        assert s.stats["watch_new_live_quote_stale"] == 0
