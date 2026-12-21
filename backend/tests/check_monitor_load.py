"""Local deterministic queue load. No market simulation or outbound network access."""

import os
import platform
import resource
import sqlite3
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from alembic import command
from alembic.config import Config

from app.monitor.delivery import dispatch, enqueue
from app.monitor.store import transaction
from app.storage import database
from app.strategy.repository import dump


def main():
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "load.db")
        os.environ["BTC_DB"] = path
        command.upgrade(Config("alembic.ini"), "head")
        db = database()
        start = time.perf_counter()
        count = 50000
        t = 1800000000000
        with transaction(db) as sql:
            sql(
                """INSERT INTO delivery(identity,topic,category,title,level,created,expires,state,sent,due,seen)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                [
                    (
                        str(i),
                        "test",
                        "system",
                        "synthetic",
                        1,
                        t - i,
                        t + 5000,
                        "server_sent",
                        t - i,
                        t - i,
                        t - i,
                    )
                    for i in range(count)
                ],
            )
            for i in range(1000):
                enqueue(sql, "pending" + str(i), "risk", "test", "synthetic", 4, t)
        seed = time.perf_counter() - start
        start = time.perf_counter()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: dispatch(db, t), range(36)))
        drain = time.perf_counter() - start
        times = []
        for i in range(200):
            start = time.perf_counter()
            with transaction(db, False) as sql:
                page = sql(
                    "SELECT * FROM delivery WHERE state='server_sent' AND id<? ORDER BY id DESC LIMIT 20",
                    (count - i * 200,),
                ).all()
                assert len(page) == 20
                assert (
                    sql(
                        "SELECT count(*) FROM delivery WHERE state='server_sent' AND seen IS NULL"
                    ).scalar()
                    == 1000
                )
            times.append((time.perf_counter() - start) * 1000)
        with transaction(db, False) as sql:
            assert sql("SELECT count(*) FROM delivery WHERE state='server_sent'").scalar() == 51000
            assert (
                sql("SELECT count(*) FROM delivery_attempt WHERE state='server_sent'").scalar()
                == 1000
            )
            assert (
                sql(
                    "SELECT count(distinct message) FROM delivery_attempt WHERE state='server_sent'"
                ).scalar()
                == 1000
            )
            assert sql("PRAGMA integrity_check").scalar() == "ok"
        db.dispose()
        print(
            dump(
                dict(
                    synthetic=True,
                    python=sys.version.split()[0],
                    arch=platform.machine(),
                    sqlite=sqlite3.sqlite_version,
                    seeded=count,
                    queued=1000,
                    workers=4,
                    duplicates=0,
                    write_s=seed,
                    drain_s=drain,
                    pages=len(times),
                    page_size=20,
                    median_ms=statistics.median(times),
                    p95_ms=sorted(times)[189],
                    max_ms=max(times),
                    db_bytes=os.path.getsize(path),
                    rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                )
            )
        )


if __name__ == "__main__":
    main()
