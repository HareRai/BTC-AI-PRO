import time

import pytest
from test_strategy import AT, sample
from test_strategy import runner as runner

from app.monitor.service import Monitor
from app.monitor.store import Schedule, transaction
from app.strategy.repository import records


def test_restart(runner, monkeypatch):
    monkeypatch.setattr("app.monitor.service.now", lambda: AT)
    c = runner.c
    s = Monitor(c)
    s.contract = runner.contract
    s.engine.run = lambda *args, **kw: sample()
    s.configure(runner.profile)
    s.run_once("close")
    s.observe_feed()
    s.update(Schedule(running=False))
    s.run_once("timer")
    assert not s.summary()["ready"]
    restart = Monitor(c)
    assert not restart.options.running
    restart.update(Schedule())
    restart.contract = s.contract
    restart.engine = s.engine
    restart.run_once("timer")
    restart.observe_feed()
    with transaction(s.db) as sql:
        assert len(records(sql, AT)) == 1
        assert sql("SELECT count(*) FROM monitor_run").scalar() == 3
        assert sql("SELECT count(*) FROM delivery WHERE state='server_sent'").scalar() > 0


def test_fault_recovery(runner, monkeypatch):
    c = runner.c
    s = Monitor(c)
    s.fetch_at = 10**14
    s.contract = runner.contract
    s.engine = runner.engine
    s.update(Schedule(running=False))
    s.start()
    try:
        with pytest.raises(RuntimeError):
            s.start()
        with monkeypatch.context() as m:

            def fault(*args, **kw):
                raise RuntimeError("private")

            m.setattr(s, "tick", fault)
            m.setattr("app.monitor.service.dispatch", fault)
            s.update(Schedule())
            for _ in range(60):
                if s.failures["strategy"] and s.failures["notify"]:
                    break
                time.sleep(0.05)
            assert s.failures["strategy"] and s.failures["notify"]
            assert not s.summary()["ready"]
        s.update(Schedule())
        for _ in range(80):
            if s.stats["cycles"] and not s.failures["notify"]:
                break
            time.sleep(0.05)
        assert s.stats["cycles"] and not s.failures["notify"]
    finally:
        s.close()
    assert not s.worker.is_alive() and not s.thread.is_alive()


def test_watch_samples_before_reading_evaluation_clock(runner, monkeypatch):
    """Synthetic races and invalid prices through the real watch transaction."""
    clock = [AT]
    stamp = [AT + 1]
    state = ["live"]
    c = runner.c
    s = Monitor(c)
    monkeypatch.setattr("app.monitor.service.now", lambda: clock[0])

    def health():
        clock[0] += 2
        return dict(state="live", connection="connected", asOf=clock[0], valid=True)

    def item(key):
        if key == "price":
            clock[0] += 1
            return dict(state=state[0], time=stamp[0], data={"price": "50000"})
        return dict(state="live", time=clock[0], data=None)

    monkeypatch.setattr(c, "status", health)
    monkeypatch.setattr(c, "item", item)

    def incidents():
        with transaction(s.db, False) as sql:
            return sql(
                "SELECT at,level,recovered FROM monitor_risk "
                "WHERE code='行情过期或不可用' ORDER BY id"
            ).all()

    s.observe_feed()
    assert incidents() == []
    assert s.stats["watch_new_live_quotes"] == 1
    stamp[0] = AT + 60000
    s.observe_feed()
    s.observe_feed()
    assert incidents() == [(AT + 6, 4, None)]
    assert s.stats["watch_future_quotes"] == 2
    stamp[0] = clock[0] + 1
    s.observe_feed()
    assert incidents() == [(AT + 6, 4, AT + 12)]
    stamp[0] = AT - 60000
    state[0] = "stale"
    s.observe_feed()
    assert incidents() == [(AT + 6, 4, AT + 12), (AT + 15, 4, None)]
