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
