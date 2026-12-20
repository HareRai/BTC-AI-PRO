"""Temporary migrated SQLite, synthetic OHLCV and private API only."""

import hashlib
import time
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from test_backtest import cfg
from test_backtest_data import fixture as fixture

from app.backtest.jobs import Queue, db, enqueue, execute, fetch, finish, progress
from app.main import Feed, create_app
from app.strategy.api import requests

BASE = "/api/v1/backtests"


@pytest.fixture
def lab(tmp_path, monkeypatch, fixture):
    path, s = fixture
    monkeypatch.setenv("BTC_DB", str(tmp_path / "bt.db"))
    monkeypatch.setenv("BTC_HISTORY", str(path))
    monkeypatch.setenv("BTC_HISTORY_SHA256", s.version)
    monkeypatch.setenv("BTC_GIT_SHA", "a" * 40)
    command.upgrade(Config("alembic.ini"), "head")
    app = create_app(Feed())
    app.state.strategies = SimpleNamespace()
    requests.clear()
    with TestClient(app) as client:
        token = "9" * 64
        monkeypatch.setenv("BTC_PRIVATE_OWNER_SHA256", hashlib.sha256(token.encode()).hexdigest())
        assert client.get(BASE).status_code == 403
        client.headers["Authorization"] = "Bearer " + token
        study = cfg(start=s.end - 3600000, end=s.end, research=False, cadence="15m")
        yield client, study, s
    requests.clear()


def wait(key):
    for _ in range(200):
        info = fetch(key)
        if info["finished"]:
            return info
        time.sleep(0.1)
    raise TimeoutError(key)


def test_routes(lab, monkeypatch):
    c, study, s = lab
    data = study.model_dump(mode="json")
    assert c.get(BASE + "/capabilities").json()["configured"]
    assert c.post(BASE, content="x" * 16385).status_code == 413
    assert c.post(BASE, json=dict(data, end=data["start"])).status_code == 422
    key = c.post(BASE, json=data).json()["id"]
    assert c.post(BASE, json=data).json()["id"] == key
    url = BASE + "/" + key
    assert c.get(url + "/metrics").status_code == 409
    assert c.post(url + "/rerun").status_code == 409
    assert c.get(BASE + "/missing").status_code == 404
    assert c.get(BASE).json()["items"][0]["id"] == key
    assert c.get(url + "/progress").json()["run"]["state"] == "等待执行"
    assert c.post(url + "/delete?confirm=" + key).status_code == 409
    execute(key)
    info = fetch(key)
    assert info["state"] == "已完成"
    assert c.get(url + "/report").json()["data"]["commit"] == "a" * 40
    for section in (
        "metrics",
        "validation",
        "costs",
        "events",
        "trades",
        "orders",
        "equity",
        "drawdown",
    ):
        assert c.get(url + "/" + section).status_code == 200
    assert len(c.get(url + "/equity?limit=2&offset=1&desc=true").json()["data"]) == 2
    assert c.get(url + "/trades?side=1&name=趋势跟随").status_code == 200
    assert c.get(url + "/trades?name=bad").status_code == 422
    for fmt, word in (("md", "历史模拟"), ("csv", "id,name"), ("json", "checksum")):
        assert word in c.get(url + "/export?format=" + fmt).text
    rerun = c.post(url + "/rerun").json()["id"]
    execute(rerun)
    assert fetch(rerun)["checksum"] == info["checksum"]
    body = dict(ids=[key, rerun])
    assert len(c.post(BASE + "/compare", json=body).json()["items"]) == 2
    assert c.post(BASE + "/compare", json=dict(ids=[key, key])).status_code == 422
    other = enqueue(study.model_copy(update=dict(start=study.start - 60000)))
    execute(other)
    assert c.post(BASE + "/compare", json=dict(ids=[key, other])).status_code == 409
    assert c.post(url + "/cancel").status_code == 409
    assert c.post(url + "/delete?confirm=x").status_code == 409
    assert c.post(url + "/delete?confirm=" + key).status_code == 200
    with db() as conn:
        assert not conn.execute("SELECT * FROM backtest_row where run_id=?", (key,)).fetchall()
        assert not conn.execute("SELECT * FROM strategy_ticket").fetchall()
    monkeypatch.delenv("BTC_HISTORY")
    assert not c.get(BASE + "/capabilities").json()["configured"]
    assert c.post(BASE, json=data).status_code == 409


def test_restart_and_capacity(lab, monkeypatch):
    c, study, s = lab
    keys = [enqueue(study.model_copy(update=dict(seed=i))) for i in range(4)]
    with pytest.raises(OverflowError):
        enqueue(study)
    progress(keys[0], "回测执行中")
    assert c.post(BASE + "/" + keys[1] + "/cancel").status_code == 200
    with pytest.raises(InterruptedError):
        execute(keys[1])
    monkeypatch.setenv("BTC_GIT_SHA", "b" * 40)
    with pytest.raises(ValueError):
        execute(keys[2])
    finish(keys[2], "已失败")
    monkeypatch.setenv("BTC_GIT_SHA", "a" * 40)
    q = Queue()
    q.start()
    try:
        assert fetch(keys[0])["state"] == "已中断"
        assert wait(keys[3])["state"] == "已完成"
        invalid = study.model_copy(update=dict(start=s.end - 500 * 86400000))
        assert wait(enqueue(invalid))["state"] == "已失败"
    finally:
        q.close()
    q = Queue(timeout=0)
    key = enqueue(study)
    q.supervise(key)
    assert fetch(key)["state"] == "已失败"


def test_failure_boundary_and_recursive_worker_limits(lab, monkeypatch):
    from app.backtest import worker

    _, study, s = lab
    # Only intercept process settings so the test suite keeps its own limits.
    limits = []
    monkeypatch.setattr(worker.os, "nice", lambda v: limits.append(v))
    monkeypatch.setattr(worker.resource, "setrlimit", lambda k, v: limits.append(v))
    key = enqueue(study)
    worker.main(key)
    assert limits == [10, (3 * 1024**3,) * 2]
    assert fetch(key)["checksum"]
    cancelled = enqueue(study)
    finish(cancelled, "已取消")
    worker.main(cancelled)
    assert fetch(cancelled)["state"] == "已取消"
    bad = enqueue(study.model_copy(update={"start": s.end - 360 * 86400000}))
    worker.main(bad)
    assert fetch(bad)["state"] == "已失败" and not fetch(bad)["report"]


def test_upgrade_preserves_phase4_tickets_and_triggers(tmp_path, monkeypatch):
    import sqlite3

    from test_strategy import ticket

    from app.strategy.repository import dump

    monkeypatch.setenv("BTC_DB", str(tmp_path / "upgrade.db"))
    alembic = Config("alembic.ini")
    command.upgrade(alembic, "0006")
    t = ticket(0, 1)
    expected = (t["id"], t["signal"], t["expires"], dump(t))
    with db() as connection:
        connection.execute("INSERT INTO strategy_ticket VALUES(?,?,?,?)", expected)
        connection.execute(
            "INSERT INTO strategy_event VALUES(1,?,?,?,?)",
            (t["id"], t["created"], "等待入场", "合成测试"),
        )
    for step in (command.upgrade, command.downgrade, command.upgrade):
        is_upgrade = step is command.upgrade
        step(alembic, "head" if is_upgrade else "0006")
        with db() as connection:
            assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not connection.execute("PRAGMA foreign_key_check").fetchall()
            assert tuple(connection.execute("SELECT * FROM strategy_ticket").fetchone()) == expected
            assert connection.execute("SELECT note FROM strategy_event").fetchone()[0] == "合成测试"
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                connection.execute("UPDATE strategy_ticket SET body='{}'")
            if is_upgrade:
                with pytest.raises(sqlite3.IntegrityError):
                    connection.execute(
                        "INSERT INTO backtest_row VALUES('orphan','trades',0,0,NULL,NULL,'{}')"
                    )
