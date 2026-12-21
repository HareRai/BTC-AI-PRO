import sqlite3

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from app.monitor.store import Preferences, cleanup, put, schedule, transaction
from app.storage import database


def test_upgrade_backup(tmp_path, monkeypatch):
    path = tmp_path / "v6.db"
    monkeypatch.setenv("BTC_DB", str(path))
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "0007")
    engine = database()
    with transaction(engine) as sql:
        sql("INSERT INTO strategy_ticket VALUES('t',1,2,'{}')")
        sql("INSERT INTO strategy_event(ticket,at,state,note) VALUES('t',1,'旧','历史')")
    command.upgrade(cfg, "head")
    with transaction(engine) as sql:
        assert sql("SELECT count(*) FROM monitor_event").scalar() == 0
        sql("INSERT INTO strategy_event(ticket,at,state,note) VALUES('t',2,'新','新事件')")
        assert sql("SELECT seq FROM monitor_event").scalar() == 2
        assert schedule(sql).running
        put(sql, "schedule", dict(running=False))
        sql("INSERT INTO monitor_run VALUES(1,2,1,'success','timer','live')")
        cleanup(sql, 90000000, 0)
        assert sql("SELECT count(*) FROM monitor_run").scalar() == 1
    with pytest.raises(IntegrityError), transaction(engine) as sql:
        put(sql, "schedule", dict(running=True))
        sql("INSERT INTO price_hit VALUES(1,'bad',1,'2','{}')")
    with transaction(engine) as sql:
        assert not schedule(sql).running
        cleanup(sql, 90000000, 1)
    with (
        sqlite3.connect(path) as src,
        sqlite3.connect(tmp_path / "copy") as dest,
        sqlite3.connect(tmp_path / "restore") as restore,
    ):
        src.backup(dest)
        dest.backup(restore)
        assert restore.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not restore.execute("PRAGMA foreign_key_check").fetchall()
        assert restore.execute("select count(*) from monitor_run").fetchone() == (0,)
        assert restore.execute("select note from strategy_event order by seq").fetchall() == [
            ("历史",),
            ("新事件",),
        ]
    engine.dispose()
    command.downgrade(cfg, "0007")
    command.upgrade(cfg, "head")
    with pytest.raises(ValueError):
        Preferences(zone="../test")
