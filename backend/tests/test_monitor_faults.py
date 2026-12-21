"""Faults use synthetic snapshots and local sqlite triggers, never public traffic."""

import httpx
import pytest
from sqlalchemy.exc import IntegrityError
from test_strategy import AT, sample
from test_strategy import runner as runner

from app.market import Market
from app.monitor.alerts import Rule, change, prices
from app.monitor.delivery import dispatch, enqueue
from app.monitor.service import Monitor
from app.monitor.store import transaction
from app.strategy.repository import records


def test_rest_timeout_and_limit_then_restore(runner, monkeypatch):
    c = runner.c
    calls = []

    def respond(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            raise httpx.ReadTimeout("synthetic timeout")
        if len(calls) == 2:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(
            200, json={"code": 0, "data": {"symbol": "BTC-USDT", "price": "50000", "time": AT}}
        )

    monkeypatch.setattr("app.market.time.sleep", lambda _: None)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        m = Market(client, c.observe)
        assert m.get("price")["time"] == AT
    assert len(calls) == 3 and c.stats["limits"] == 1 and c.stats["rest_errors"] == 2
    s = Monitor(c)
    c.status = lambda: dict(
        valid=False, session=1, state="limited", connection="connected", stats=c.stats.copy()
    )
    s.run_once("timer")
    s.observe_feed()
    assert not s.summary()["ready"]
    c.status = lambda: dict(
        valid=True, session=1, state="live", connection="connected", stats=c.stats.copy()
    )
    s.observe_feed()
    with transaction(s.db) as sql:
        assert (
            sql(
                "SELECT count(*) FROM monitor_risk WHERE recovered IS NOT NULL AND code IN ('REST 请求失败','API 请求受限')"
            ).scalar()
            == 2
        )


def test_injected_write_failure_retries_atomic_event(runner, monkeypatch):
    s = Monitor(runner.c)
    s.engine = runner.engine
    s.contract = runner.contract
    s.configure(runner.profile)
    with transaction(s.db) as sql:
        sql("""CREATE TRIGGER fail_signal BEFORE INSERT ON monitor_signal BEGIN
           SELECT RAISE(ABORT,'synthetic fault'); END""")
    with pytest.raises(IntegrityError) as failure:
        s.run_once("close")
    s.error("strategy", failure.value)
    assert s.failures["database"] and not s.summary()["ready"]
    with transaction(s.db) as sql:
        assert not records(sql, AT)
        for table in ("monitor_event", "monitor_signal", "delivery", "strategy_event"):
            assert sql("SELECT count(*) FROM " + table).scalar() == 0
        sql("DROP TRIGGER fail_signal")
    s.run_once("close")
    s.observe_feed()
    s.observe_feed()
    with transaction(s.db) as sql:
        assert len(records(sql, AT)) == 1
        assert sql("SELECT count(*) FROM monitor_signal WHERE ticket IS NOT NULL").scalar() == 1
        assert sql("SELECT recovered FROM monitor_risk WHERE code='数据库异常'").scalar()
        with pytest.raises(IntegrityError):
            sql("UPDATE monitor_signal SET body='{}'")


def test_bad_frame_or_future_cannot_issue(runner):
    s = Monitor(runner.c)
    s.contract = runner.contract
    s.configure(runner.profile)
    for case in ("unclosed", "missing", "future", "invalid", "conflict"):
        a = sample()
        f = a["frames"]["5m"]
        if case == "unclosed":
            f["preview"] = True
        elif case == "missing":
            del a["frames"]["1d"]
        elif case == "future":
            f["available_at"] = AT + 1
        elif case == "invalid":
            f["indicators"]["rsi"] = None
        else:
            a["critical_conflict"] = True
        s.engine.run = lambda *args, **kw: a
        s.key = None
        s.run_once("close")
        with transaction(s.db) as sql:
            assert not records(sql, AT)
            assert not s.summary()["ready"]


def test_capacity_expiry_stale_and_cooldown(runner):
    with transaction(runner.db) as sql:
        for i in range(50):
            change(
                sql,
                str(i),
                Rule(
                    name="示例",
                    mode="up",
                    target="12",
                    repeat=True,
                    expires=AT + 20000,
                    cooldown=60,
                ),
                AT,
            )
        with pytest.raises(ValueError):
            change(sql, "51", Rule(name="超量", mode="up", target="12"), AT)
        for t, v in [
            (AT - 1, 11),
            (AT + 1, 12),
            (AT + 2, 11),
            (AT + 3, 12),
            (AT + 4, 10),
            (AT + 5, 13),
            (AT + 20000, 13),
        ]:
            prices(sql, t, {"price": (t, v)})
        assert sql("SELECT count(*) FROM price_hit").scalar() == 50
        assert not sql("SELECT count(*) FROM price_rule WHERE enabled").scalar()
        assert sql("SELECT count(*) FROM delivery").scalar() == 50
    dispatch(runner.db, AT + 30000)
    with transaction(runner.db) as sql:
        assert sql("SELECT count(*) FROM delivery WHERE state='pending'").scalar() == 18
    dispatch(runner.db, AT + 31000)
    with transaction(runner.db) as sql:
        assert sql("SELECT count(*) FROM delivery WHERE state='server_sent'").scalar() == 50


def test_delivery_timeout_after_claim(runner, monkeypatch):
    clock = iter([0, 4, 4])
    monkeypatch.setattr("app.monitor.delivery.monotonic", lambda: next(clock))
    with transaction(runner.db) as sql:
        enqueue(sql, "slow", "system", "slow", "模拟超时", 1, AT)
    dispatch(runner.db, AT)
    with transaction(runner.db) as sql:
        assert sql("SELECT reason FROM delivery").scalar() == "TimeoutError"
