import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_strategy import AT, sample
from test_strategy import runner as runner

from app.monitor.journal import archive, decision, project
from app.monitor.store import transaction
from app.strategy.lifecycle import advance
from app.strategy.repository import records


@pytest.mark.parametrize("d", [-1, 1])
def test_journal(runner, d):
    s = runner
    s.engine.run = lambda *args, **kw: sample(0, d)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda _: s.tick(journal=decision), range(5)))
    with transaction(s.db) as sql:
        ticket = records(sql, AT)[0]["snapshot"]
        row = sql("SELECT body FROM monitor_signal WHERE ticket=?", (ticket["id"],)).scalar()
        info = json.loads(row)
        assert info["confirmed"] and info["side"] == d and len(info["frames"]) == 8
        assert sql("SELECT count(*) FROM strategy_ticket").scalar() == 1
        archive(sql, ticket["id"], AT)
        archive(sql, ticket["id"], AT)
        project(sql)
        project(sql)
        assert len(records(sql, AT, active=True)) == 0
        assert advance(ticket, "已归档", AT, 1, 2) == "已归档"
        assert sql("SELECT count(*) FROM strategy_event WHERE state='已归档'").scalar() == 1
        assert sql("SELECT count(*) FROM delivery WHERE category='strategy'").scalar() == 2
        assert records(sql, AT)[0]["snapshot"] == ticket
        with pytest.raises(LookupError):
            archive(sql, "none", AT)


def test_deadline(runner):
    with pytest.raises(TimeoutError):
        runner.tick(journal=decision, deadline=0)
    with transaction(runner.db) as sql:
        for table in ("strategy_ticket", "monitor_signal", "delivery", "monitor_event"):
            assert not sql("SELECT count(*) FROM " + table).scalar()


def test_no_preview(runner):
    runner.engine.run = lambda *args, **kw: dict(sample(), preview=True)
    runner.tick(journal=decision)
    with transaction(runner.db) as sql:
        assert sql("SELECT kind FROM monitor_signal").scalar() == "暂停生成策略"
        assert not records(sql, AT)


def test_pause_is_not_a_recovery(runner):
    from app.monitor.alerts import assess, market_items
    from app.strategy.repository import event

    s = runner
    s.tick(journal=decision)
    with transaction(s.db) as sql:
        key = records(sql, AT)[0]["snapshot"]["id"]
        project(sql)
        s.analysis["frames"]["1m"]["volatility"]["rank"] = 0.92
        assess(sql, AT, s.c, s, s.c.status(), {}, market_items(s.c))
        assert (
            sql(
                "SELECT ticket FROM monitor_risk WHERE code='策略风险升高' AND recovered IS NULL"
            ).scalar()
            == key
        )
        event(sql, key, AT + 1, "监控暂停", "合成断线")
        project(sql)
        assert (
            sql(
                "SELECT count(*) FROM monitor_risk WHERE ticket=? AND recovered IS NULL", (key,)
            ).scalar()
            == 2
        )
        assert sql("SELECT count(*) FROM monitor_signal WHERE kind='风险升高'").scalar() == 1
        event(sql, key, AT + 2, "已失效", "合成失效")
        project(sql)
        assert sql("SELECT recovered FROM monitor_risk WHERE code='监控暂停'").scalar() == AT + 2
        assert (
            sql(
                "SELECT count(*) FROM monitor_risk WHERE ticket=? AND recovered IS NULL", (key,)
            ).scalar()
            == 0
        )
        assert sql("SELECT count(*) FROM monitor_signal WHERE kind='策略失效'").scalar() == 1
        assert sql("SELECT count(*) FROM delivery WHERE reason='PlanEnded'").scalar() >= 1
