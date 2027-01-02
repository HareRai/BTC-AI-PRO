import os
import sqlite3
from contextlib import closing

import pytest

from app import deployment


def initialized(path, revision="0010"):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE alembic_version(version_num TEXT NOT NULL)")
        conn.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
    return path


@pytest.fixture
def stage(tmp_path):
    return {
        "BTC_ENV": "staging",
        "BTC_PRIVATE_OWNER_SHA256": "1" * 64,  # fixture only
        "BTC_DB": str(initialized(tmp_path / "staging space.db")),
        "AI_ENABLED": "0",
        "AI_PROVIDER": "local",
        "AI_EXTERNAL_AUTHORIZED": "0",
        "AI_DAILY_BUDGET": "0",
        "AI_MONTHLY_BUDGET": "0",
        "AI_DAILY_REQUEST_LIMIT": "0",
        "AI_MONTHLY_REQUEST_LIMIT": "0",
        "OPENAI_API_KEY": "",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"BTC_ENV": "development"},
        {"BTC_PRIVATE_OWNER_SHA256": ""},
        {"BTC_DB": "relative.db"},
        {"BTC_DB": "/this-file-does-not-exist/db"},
        {"BTC_ENV": "production"},
        {"AI_PROVIDER": "mock"},
        {"AI_ENABLED": "1"},
        {"AI_ENABLED": "false"},
        {"AI_EXTERNAL_AUTHORIZED": "1"},
        {"AI_MONTHLY_BUDGET": "1"},
        {"AI_DAILY_REQUEST_LIMIT": "1"},
        {"OPENAI_API_KEY": "fixture"},
    ],
)
def test_fail_closed(stage, changes):
    with pytest.raises(deployment.DeploymentError) as err:
        deployment.settings(stage | changes)
    assert "fixture" not in str(err.value)


def test_symlink_refused(stage, tmp_path):
    link = tmp_path / "link.db"
    link.symlink_to(stage["BTC_DB"])
    with pytest.raises(deployment.DeploymentError, match="regular database"):
        deployment.settings(stage | {"BTC_DB": str(link)})


def test_wal_and_launch_flags(stage, monkeypatch):
    calls = []
    monkeypatch.setattr(
        deployment.uvicorn, "run", lambda app, **kwargs: calls.append((app, kwargs))
    )
    for key, value in stage.items():
        monkeypatch.setenv(key, value)
    umask = os.umask(0o077)
    try:
        deployment.main()
    finally:
        os.umask(umask)
    [(app, flags)] = calls
    assert app == "app.main:app"
    assert (flags["host"], flags["workers"], flags["access_log"]) == ("127.0.0.1", 1, False)
    with closing(sqlite3.connect(stage["BTC_DB"])) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_existing_schema_required(tmp_path):
    wrong = initialized(tmp_path / "old.db", "0009")
    with pytest.raises(deployment.DeploymentError, match="migration head"):
        deployment.prepare(wrong)
    with pytest.raises(deployment.DeploymentError, match="not initialized"):
        deployment.prepare(tmp_path / "missing.db")
    assert not (tmp_path / "missing.db").exists()


@pytest.mark.parametrize(
    ("version", "safe"),
    [((3, 51, 2), False), ((3, 51, 3), True), ((3, 50, 7), True), ((3, 44, 6), True)],
)
def test_safe_sqlite(version, safe):
    assert deployment.safe_sqlite(version) is safe


def test_production_mode_requires_private_volume(stage, tmp_path, monkeypatch):
    monkeypatch.setattr(deployment, "EPHEMERAL", ())
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 51, 2))
    path = tmp_path / "staging space.db"
    tmp_path.chmod(0o700)
    path.chmod(0o644)
    production = stage | {"BTC_ENV": "production"}
    with pytest.raises(deployment.DeploymentError, match="owner-only"):
        deployment.settings(production)
    path.chmod(0o600)
    with pytest.raises(deployment.DeploymentError, match="WAL reset"):
        deployment.settings(production)
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 51, 3))
    assert deployment.settings(production) == path
