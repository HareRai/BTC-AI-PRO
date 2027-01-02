"""Single-instance, loopback-only launch profile for approved deployments."""

import os
import re
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

import uvicorn

CURRENT_REVISION = "0010"
EPHEMERAL = (Path("/tmp"), Path("/var/tmp"), Path("/run"), Path("/dev/shm"))


class DeploymentError(ValueError):
    """Operator-facing errors contain setting names, never setting values."""


def safe_sqlite(version: tuple[int, ...]) -> bool:
    return version >= (3, 51, 3) or version in {(3, 44, 6), (3, 50, 7)}


def settings(env: Mapping[str, str]) -> Path:
    profile = env.get("BTC_ENV", "")
    if profile not in {"staging", "production"}:
        raise DeploymentError("BTC_ENV must be staging or production")
    if not re.fullmatch(r"[a-f0-9]{64}", env.get("BTC_PRIVATE_OWNER_SHA256", "")):
        raise DeploymentError("BTC_PRIVATE_OWNER_SHA256 must be configured")
    if (
        env.get("AI_PROVIDER", "local") != "local"
        or env.get("AI_EXTERNAL_AUTHORIZED", "0") != "0"
        or env.get("OPENAI_API_KEY")
        or any(
            env.get(name, "0") != "0"
            for name in (
                "AI_ENABLED",
                "AI_DAILY_BUDGET",
                "AI_MONTHLY_BUDGET",
                "AI_DAILY_REQUEST_LIMIT",
                "AI_MONTHLY_REQUEST_LIMIT",
            )
        )
    ):
        raise DeploymentError("release profile requires Local AI and zero external budget")
    path = Path(env.get("BTC_DB", ""))
    if not path.is_absolute() or path.is_symlink():
        raise DeploymentError("BTC_DB must be an absolute path to a regular database")
    resolved = path.resolve()
    if not resolved.is_file():
        raise DeploymentError("BTC_DB must exist; run the documented migration first")
    if profile == "production":
        if any(resolved.is_relative_to(root) for root in EPHEMERAL):
            raise DeploymentError("production BTC_DB must not use a temporary directory")
        if resolved.parent.stat().st_mode & 0o077 or resolved.stat().st_mode & 0o077:
            raise DeploymentError("production database directory and file must be owner-only")
        if not safe_sqlite(sqlite3.sqlite_version_info):
            raise DeploymentError("production requires a SQLite release with the WAL reset fix")
    return resolved


def prepare(path: Path) -> None:
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=rw", uri=True, timeout=5)) as db:
            revisions = db.execute("SELECT version_num FROM alembic_version").fetchall()
            if revisions != [(CURRENT_REVISION,)]:
                raise DeploymentError("database migration head does not match this release")
            if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
                raise DeploymentError("SQLite WAL is unavailable; check the local disk")
    except sqlite3.Error:
        raise DeploymentError("database could not be opened or is not initialized") from None


def main() -> None:
    os.umask(0o077)
    try:
        path = settings(os.environ)
        prepare(path)
    except DeploymentError as exc:
        raise SystemExit(f"Deployment preflight: {exc}") from None
    os.environ["BTC_DB"] = str(path)
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        workers=1,
        proxy_headers=False,
        access_log=False,
        limit_concurrency=32,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=60,
        ws_max_size=1024,
        ws_max_queue=1,
    )


if __name__ == "__main__":
    main()
