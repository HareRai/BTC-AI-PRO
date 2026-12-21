import pytest
from test_strategy import AT
from test_strategy import runner as runner

from app.monitor.delivery import allowed, claim, dispatch, enqueue
from app.monitor.store import Preferences, put, transaction


@pytest.mark.parametrize(
    "p,expected",
    [
        (dict(enabled=False), False),
        (dict(risk=False), False),
        (dict(start=1380, end=60, critical=False), False),
        (dict(start=1380, end=60), True),
        (dict(start=30, end=60), True),
    ],
)
def test_permissions(p, expected):
    assert allowed(Preferences(**p), 0, "risk", 4, None) == expected
    assert not allowed(Preferences(score=80), 0, "signal", 2, 79)
    assert not allowed(Preferences(minimum=3), 0, "risk", 2, None)


def test_lease(runner):
    engine = runner.db
    with transaction(engine) as sql:
        for key in ("1", "1", "2"):
            enqueue(sql, key, "signal", "a", "测试", 1, AT)
        enqueue(sql, "urgent", "risk", "a", "测试", 4, AT)
        enqueue(sql, "expired", "risk", "b", "测试", 0, AT, expires=AT + 50)
    assert [r.identity for r in claim(engine, AT + 100)] == ["urgent", "1"]
    assert not claim(engine, AT + 200)
    dispatch(engine, AT + 11000)
    dispatch(engine, AT + 12000)
    with transaction(engine) as sql:
        assert dict(sql("SELECT identity,state FROM delivery").all()) == {
            "1": "server_sent",
            "2": "cancelled",
            "urgent": "server_sent",
            "expired": "expired",
        }
        assert sql("select count(*) from delivery_attempt where state='server_sent'").scalar() == 2
        enqueue(sql, "3", "price", "3", "测试", 0, AT)
        put(sql, "preferences", dict(price=False))
    dispatch(engine, AT + 15000)
    with transaction(engine) as sql:
        assert sql("select state from delivery where identity='3'").scalar() == "cancelled"


def test_retry(runner):
    def fault(_):
        raise TimeoutError("sensitive marker")

    with transaction(runner.db) as sql:
        enqueue(sql, "item", "risk", "a", "测试", 2, AT)
    for i in range(6):
        dispatch(runner.db, AT + i * 20000, fault)
    with transaction(runner.db) as sql:
        assert tuple(sql("select state,tries,reason from delivery").one()) == (
            "failed",
            4,
            "TimeoutError",
        )
