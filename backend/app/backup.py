"""Operator-only SQLite archives; restores never replace an existing database."""

import argparse
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import sys
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

SIDECARS = ("-wal", "-shm", "-journal")


class BackupError(ValueError):
    """An invalid source, archive, or restore target."""


@dataclass(frozen=True)
class ArchiveInfo:
    revision: str
    sha256: str
    bytes: int


def existing(path: Path) -> Path:
    path = path.resolve()
    if not path.is_file():
        raise BackupError("数据库文件不存在")
    return path


def require_standalone(path: Path) -> None:
    if any(os.path.lexists(str(path) + suffix) for suffix in SIDECARS):
        raise BackupError("存在 SQLite 日志文件；请使用独立的已验证备份")


def readonly(path: Path, *, frozen: bool = False) -> sqlite3.Connection:
    options = "?mode=ro&immutable=1" if frozen else "?mode=ro"
    return sqlite3.connect(path.as_uri() + options, uri=True, timeout=1)


def checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify(path: Path, expected: str) -> ArchiveInfo:
    """Check an offline archive against the digest saved when it was created."""
    if not re.fullmatch("[0-9a-f]{64}", expected):
        raise BackupError("需要来自原备份记录的 SHA256")
    path = existing(path)
    require_standalone(path)
    if not hmac.compare_digest(checksum(path), expected):
        raise BackupError("SHA256 不匹配")
    with closing(readonly(path, frozen=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise BackupError("SQLite 完整性检查失败")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise BackupError("SQLite 外键检查失败")
        tables = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' "
                "AND name IN ('alembic_version', 'feed_health')"
            )
        }
        if tables != {"alembic_version", "feed_health"}:
            raise BackupError("不是已迁移的 BTC AI Pro 数据库")
        revisions = db.execute("SELECT version_num FROM alembic_version").fetchall()
        if len(revisions) != 1 or not re.fullmatch(r"[0-9]{4}", str(revisions[0][0])):
            raise BackupError("Alembic 版本记录无效")
    require_standalone(path)
    if not hmac.compare_digest(checksum(path), expected):
        raise BackupError("校验期间备份发生变化")
    return ArchiveInfo(str(revisions[0][0]), expected, path.stat().st_size)


@contextmanager
def staging(destination: Path) -> Iterator[Path]:
    if os.path.lexists(destination):
        raise BackupError("目标已存在；禁止覆盖")
    require_standalone(destination)
    # A same-filesystem private directory also keeps SQLite temporary files private.
    with TemporaryDirectory(prefix=".btc-backup-", dir=destination.parent) as directory:
        file = Path(directory) / "snapshot.db"
        fd = os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        yield file


def publish(staged: Path, destination: Path) -> None:
    with staged.open("rb") as file:
        os.fsync(file.fileno())
    require_standalone(destination)
    # Unlike replace(), link() fails if another process created this name.
    try:
        os.link(staged, destination)
    except FileExistsError:
        raise BackupError("目标已存在；禁止覆盖") from None
    fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def create(source: Path, destination: Path, timeout: int = 120) -> ArchiveInfo:
    if not 1 <= timeout <= 3600:
        raise BackupError("备份复制超时必须在 1 到 3600 秒之间")
    source = existing(source)
    with staging(destination) as staged:
        deadline = monotonic() + timeout

        def progress(_status: int, _remaining: int, _total: int) -> None:
            if monotonic() >= deadline:
                raise BackupError("SQLite 备份复制超时")

        # The backup API includes committed pages from WAL and never copies sidecars by hand.
        with closing(readonly(source)) as db, closing(sqlite3.connect(staged)) as out:
            db.backup(out, pages=128, progress=progress, sleep=0.05)
            if out.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
                raise BackupError("无法生成独立的 SQLite 备份")
        report = verify(staged, checksum(staged))
        publish(staged, destination)
        return report


def restore(archive: Path, destination: Path, expected: str) -> ArchiveInfo:
    archive = existing(archive)
    require_standalone(archive)
    with staging(destination) as staged:
        shutil.copyfile(archive, staged)
        require_standalone(archive)
        report = verify(staged, expected)
        publish(staged, destination)
        return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    backup = actions.add_parser("create", help="备份活动数据库，目标必须不存在")
    backup.add_argument("source", type=Path)
    backup.add_argument("destination", type=Path)
    backup.add_argument("--timeout", type=int, default=120, help="复制阶段超时（秒）")
    check = actions.add_parser("verify", help="核对独立备份")
    check.add_argument("source", type=Path)
    check.add_argument("--sha256", required=True)
    recover = actions.add_parser("restore", help="从已验证备份恢复到新文件")
    recover.add_argument("source", type=Path)
    recover.add_argument("destination", type=Path)
    recover.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "create":
            report = create(args.source, args.destination, args.timeout)
        elif args.action == "verify":
            report = verify(args.source, args.sha256)
        else:
            report = restore(args.source, args.destination, args.sha256)
    except BackupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error) as exc:
        # Do not place private paths, database content or SQL arguments in logs.
        print(f"备份操作失败：{type(exc).__name__}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(report) | {"checked_at": datetime.now(UTC).isoformat()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
