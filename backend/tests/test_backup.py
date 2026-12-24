"""Private, synthetic databases only; no network calls or real records."""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app import backup
from app.monitor.delivery import dispatch, enqueue
from app.monitor.store import put, transaction
from app.storage import database

AT = 1797724804000


def migrate(monkeypatch, path, revision="head"):
    monkeypatch.setenv("BTC_DB", str(path))
    command.upgrade(Config("alembic.ini"), revision)
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "app.backup", *map(str, args)], capture_output=True, text=True
    )


def test_live_wal_backup_preserves_data_and_restored_delivery_dedup(monkeypatch, tmp_path):
    live, archive, restored = (tmp_path / name for name in ("live.db", "saved.db", "next.db"))
    revision = migrate(monkeypatch, live)
    engine = database()
    with closing(sqlite3.connect(live)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            connection.execute(
                "INSERT INTO strategy_ticket VALUES('synthetic-strategy', ?, ?, ?)",
                (AT, AT + 6000, '{"synthetic":"unchanged"}'),
            )
            connection.execute(
                "INSERT INTO strategy_event VALUES(1,'synthetic-strategy',?,'观察','synthetic')",
                (AT,),
            )
            connection.execute(
                "INSERT INTO ai_snapshot VALUES('synthetic-snapshot', ?, ?, ?)",
                (AT, AT + 9000, '{"synthetic":"snapshot"}'),
            )
            connection.execute(
                "INSERT INTO ai_report(id,snapshot,at,kind,body) VALUES"
                "('synthetic-report','synthetic-snapshot',?,'local','{}')",
                (AT,),
            )
            connection.execute(
                """INSERT INTO ai_job(id,snapshot,at,expires,state,provider,policy,report)
                VALUES('synthetic-job','synthetic-snapshot',?,?,'complete','local','test',
                'synthetic-report')""",
                (AT, AT + 9000),
            )
            connection.execute("INSERT INTO ai_request VALUES('synthetic-request','synthetic-job')")
        with transaction(engine) as sql:
            put(sql, "schedule", {"running": False})
            enqueue(sql, "synthetic-delivery", "risk", "test", "测试", 4, AT)
        dispatch(engine, AT)
        assert Path(str(live) + "-wal").stat().st_size > 0
        with closing(sqlite3.connect(live.as_uri() + "?immutable=1", uri=True)) as only_main:
            assert only_main.execute("SELECT count(*) FROM strategy_ticket").fetchone() == (0,)
        snapshot = backup.create(live, archive)
        assert snapshot.revision == revision and snapshot.bytes == archive.stat().st_size
        assert archive.stat().st_mode & 0o777 == 0o600
        assert not Path(str(archive) + "-wal").exists()
        with connection:
            connection.execute("INSERT INTO feed_health VALUES (1, 123, 'post-snapshot')")
        assert backup.verify(archive, snapshot.sha256) == snapshot
        assert backup.restore(archive, restored, snapshot.sha256) == snapshot
    engine.dispose()
    assert restored.stat().st_mode & 0o777 == 0o600
    with closing(sqlite3.connect(restored)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT count(*) FROM feed_health").fetchone() == (0,)
        assert db.execute("SELECT id,body FROM strategy_ticket").fetchall() == [
            ("synthetic-strategy", '{"synthetic":"unchanged"}')
        ]
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE strategy_ticket SET body='{}'")
        assert db.execute("SELECT ticket, state FROM strategy_event").fetchall() == [
            ("synthetic-strategy", "观察")
        ]
        assert db.execute(
            "SELECT q.id, s.body, r.id FROM ai_request q JOIN ai_job j ON q.job=j.id "
            "JOIN ai_snapshot s ON j.snapshot=s.id JOIN ai_report r ON r.id=j.report"
        ).fetchall() == [("synthetic-request", '{"synthetic":"snapshot"}', "synthetic-report")]
    monkeypatch.setenv("BTC_DB", str(restored))
    new_engine = database()
    with transaction(new_engine) as sql:
        assert sql("SELECT body FROM monitor_config WHERE name='schedule'").scalar() == (
            '{"running":false}'
        )
        enqueue(sql, "synthetic-delivery", "risk", "test", "测试", 4, AT + 1000)
    dispatch(new_engine, AT + 1000)
    with transaction(new_engine, False) as sql:
        assert sql("SELECT identity, state FROM delivery").all() == [
            ("synthetic-delivery", "server_sent")
        ]
        assert sql("SELECT state FROM delivery_attempt ORDER BY id").scalars().all() == [
            "sending",
            "server_sent",
        ]
    new_engine.dispose()


def test_cli_old_revision_restore_then_migrate_isolated_copy(monkeypatch, tmp_path):
    old, archive, recovered, bad_target = [
        tmp_path / name for name in ("old #1.db", "upstream.db", "new.db", "bad.db")
    ]
    assert migrate(monkeypatch, old, "0008") == "0008"
    with closing(sqlite3.connect(old)) as connection, connection:
        connection.execute("INSERT INTO feed_health VALUES(1, 42, 'synthetic')")
    result = cli("create", old, archive)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    digest = data["sha256"]
    assert data["revision"] == "0008" and data["bytes"] == archive.stat().st_size
    assert data["checked_at"].endswith("+00:00")
    assert cli("verify", archive, "--sha256", digest).returncode == 0
    result = cli("restore", archive, bad_target, "--sha256", "b" * 64)
    assert result.returncode == 1 and "SHA256" in result.stderr and not bad_target.exists()
    assert cli("restore", archive, recovered, "--sha256", digest).returncode == 0
    assert cli("restore", archive, recovered, "--sha256", digest).returncode == 1
    assert backup.checksum(recovered) == digest
    assert migrate(monkeypatch, recovered) != "0008"
    with closing(sqlite3.connect(recovered)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert connection.execute("SELECT observed_ms FROM feed_health").fetchall() == [(42,)]
    assert backup.verify(archive, digest).revision == "0008"


def test_invalid_foreign_keys_and_nonproject_database_fail_closed(monkeypatch, tmp_path):
    live, archive = (tmp_path / name for name in ("live.db", "no.db"))
    migrate(monkeypatch, live)
    with closing(sqlite3.connect(live)) as connection, connection:
        # Explicitly invalid isolated fixture to exercise the checker.
        connection.execute("INSERT INTO ai_request VALUES('orphan','missing')")
    with pytest.raises(backup.BackupError, match="外键"):
        backup.create(live, archive)
    assert not archive.exists()
    no_schema = tmp_path / "unrelated.db"
    with closing(sqlite3.connect(no_schema)) as connection:
        connection.execute("CREATE TABLE unrelated(id INTEGER)")
    with pytest.raises(backup.BackupError, match="不是已迁移"):
        backup.create(no_schema, archive)
    assert not archive.exists()
    assert not list(tmp_path.glob(".btc-backup-*"))


def test_bad_archive_sidecars_and_corruption_never_write_destination(monkeypatch, tmp_path):
    live, archive, target = (tmp_path / name for name in ("live.db", "archive.db", "target.db"))
    migrate(monkeypatch, live)
    info = backup.create(live, archive)
    sidecar = Path(str(archive) + "-wal")
    sidecar.touch()
    with pytest.raises(backup.BackupError, match="SQLite 日志"):
        backup.verify(archive, info.sha256)
    with pytest.raises(backup.BackupError, match="SQLite 日志"):
        backup.restore(archive, target, info.sha256)
    sidecar.unlink()
    archive.write_bytes(b"intentionally invalid file")
    assert cli("verify", archive, "--sha256", backup.checksum(archive)).returncode == 1
    assert cli("verify", archive, "--sha256", "invalid").returncode == 1
    assert not target.exists()


def test_create_rejects_existing_paths_missing_database_and_timeout(monkeypatch, tmp_path):
    live, archive = (tmp_path / name for name in ("live.db", "archive.db"))
    with pytest.raises(backup.BackupError, match="不存在"):
        backup.create(live, archive)
    assert not live.exists()
    migrate(monkeypatch, live)
    with pytest.raises(backup.BackupError, match="超时"):
        backup.create(live, archive, timeout=0)
    archive.symlink_to(tmp_path / "missing")
    with pytest.raises(backup.BackupError, match="禁止覆盖"):
        backup.create(live, archive)
    assert archive.is_symlink()
    archive.unlink()
    times = iter((0.0, 120.0))
    monkeypatch.setattr(backup, "monotonic", lambda: next(times))
    with pytest.raises(backup.BackupError, match="复制超时"):
        backup.create(live, archive)
    assert not archive.exists() and not list(tmp_path.glob(".btc-backup-*"))


def test_publication_refuses_to_clobber_concurrently_created_target(tmp_path):
    path, target = tmp_path / "staged.db", tmp_path / "next.db"
    path.write_bytes(b"backup")
    target.write_bytes(b"other")
    with pytest.raises(backup.BackupError, match="禁止覆盖"):
        backup.publish(path, target)
    assert target.read_bytes() == b"other"


def test_direct_cli_outcomes_and_invalid_migration_record(monkeypatch, capsys, tmp_path):
    live, archive, target = (tmp_path / name for name in ("source.db", "saved.db", "restore.db"))
    migrate(monkeypatch, live)
    assert backup.main(["create", str(live), str(archive)]) == 0
    digest = json.loads(capsys.readouterr().out)["sha256"]
    assert backup.main(["verify", str(archive), "--sha256", digest]) == 0
    assert backup.main(["restore", str(archive), str(target), "--sha256", digest]) == 0
    assert backup.main(["create", str(live), str(archive)]) == 1
    assert "禁止覆盖" in capsys.readouterr().err
    with closing(sqlite3.connect(archive)) as connection, connection:
        connection.execute("UPDATE alembic_version SET version_num='unknown'")
    assert backup.main(["verify", str(archive), "--sha256", backup.checksum(archive)]) == 1
    assert "Alembic" in capsys.readouterr().err
    archive.write_bytes(b"not sqlite")
    assert backup.main(["verify", str(archive), "--sha256", backup.checksum(archive)]) == 1
    error = capsys.readouterr().err
    assert "DatabaseError" in error and str(archive) not in error


def test_verify_reports_change_between_archive_reads(monkeypatch, tmp_path):
    live, archive = (tmp_path / name for name in ("live.db", "archive.db"))
    migrate(monkeypatch, live)
    info = backup.create(live, archive)
    sums = iter((info.sha256, "a" * 64))
    monkeypatch.setattr(backup, "checksum", lambda _path: next(sums))
    with pytest.raises(backup.BackupError, match="备份发生变化"):
        backup.verify(archive, info.sha256)
