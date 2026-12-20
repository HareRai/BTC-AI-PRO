"""One supervised process per task. Never share market services with the worker."""

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from uuid import uuid4

from ..archive import now
from ..strategy.repository import dump
from .config import Study
from .data import Snapshot
from .report import canonical, result, runtime

DONE = "已完成"
STATES = (
    "等待执行",
    "数据检查中",
    "数据准备中",
    "指标预热中",
    "回测执行中",
    "绩效计算中",
    "稳健性分析中",
    DONE,
    "已失败",
    "已取消",
    "已中断",
)


@contextmanager
def db():
    conn = sqlite3.connect(os.getenv("BTC_DB", "btc.db"), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            yield conn
    finally:
        conn.close()


def source():
    path = os.getenv("BTC_HISTORY", "")
    version = os.getenv("BTC_HISTORY_SHA256", "")
    sha = os.getenv("BTC_GIT_SHA", "")
    if (
        not os.path.isfile(path)
        or not re.fullmatch("[0-9a-f]{64}", version)
        or not re.fullmatch("[0-9a-f]{40}", sha)
    ):
        raise ValueError("未配置只读历史快照、摘要及代码版本")
    return path, version, sha


def enqueue(c):
    _, version, sha = source()
    body = dump(c.model_dump(mode="json"))
    key = uuid4().hex
    signature = hashlib.sha256((body + version + sha).encode()).hexdigest()
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute(
            "SELECT id FROM backtest_run WHERE signature=? AND finished IS NULL", (signature,)
        ).fetchone()
        if old:
            return old[0]
        if (
            conn.execute("SELECT count(*) FROM backtest_run WHERE finished IS NULL").fetchone()[0]
            >= 4
        ):
            raise OverflowError("队列已满")
        conn.execute(
            "INSERT INTO backtest_run(id,signature,data_version,commit_sha,config,state,created) VALUES(?,?,?,?,?,?,?)",
            (key, signature, version, sha, body, STATES[0], now()),
        )
    return key


def fetch(key):
    with db() as conn:
        row = conn.execute("SELECT * FROM backtest_run WHERE id=?", (key,)).fetchone()
    if not row:
        raise LookupError("任务不存在")
    info = dict(row)
    for field in ("config", "progress", "report"):
        if info[field]:
            info[field] = json.loads(info[field])
    return info


def finish(key, state, error=None):
    with db() as conn:
        return conn.execute(
            "UPDATE backtest_run SET state=?,finished=?,error=? WHERE id=? AND finished IS NULL",
            (state, now(), error, key),
        ).rowcount


def progress(key, state, processed=0, at=None, trades=0):
    with db() as conn:
        if not conn.execute(
            "UPDATE backtest_run SET state=?,started=coalesce(started,?),progress=? WHERE id=? AND finished IS NULL",
            (state, now(), dump(dict(processed=processed, at=at, trades=trades)), key),
        ).rowcount:
            raise InterruptedError("cancelled")


def store(key, report, rows):
    checksum = canonical(report, rows)
    report.update(environment=runtime())
    with db() as conn:
        for kind, items in rows.items():
            for i in range(0, len(items), 500):
                values = []
                for j, x in enumerate(items[i : i + 500], i):
                    t = x.get("ticket", x)
                    stamp = x.get("at", t.get("signal", 0))
                    values.append((key, kind, j, stamp, t.get("name"), t.get("side"), dump(x)))
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if not conn.execute(
                        "SELECT 1 FROM backtest_run WHERE id=? AND finished IS NULL", (key,)
                    ).fetchone():
                        raise InterruptedError("cancelled")
                    conn.executemany("INSERT INTO backtest_row VALUES(?,?,?,?,?,?,?)", values)
        conn.execute(
            "UPDATE backtest_run SET state=?,report=?,checksum=?,finished=? WHERE id=? AND finished IS NULL",
            (DONE, dump(report), checksum, now(), key),
        )


def execute(key):
    progress(key, "数据检查中")
    info = fetch(key)
    path, version, sha = source()
    if (info["data_version"], info["commit_sha"]) != (version, sha):
        raise ValueError("任务版本发生变化")

    def update(*args):
        progress(key, *args)

    data = Snapshot(path, version, update)
    c = Study.model_validate(info["config"])
    report, rows = result(data, c, update)
    report["commit"] = sha
    store(key, report, rows)


class Queue:
    def __init__(self, timeout=14400):
        self.timeout = timeout
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def start(self):
        with db() as conn:
            conn.execute(
                "UPDATE backtest_run SET state='已中断',finished=?,error='服务重启，需重新执行' WHERE finished IS NULL AND started IS NOT NULL",
                (now(),),
            )
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(15)

    def loop(self):
        while not self.stop.wait(0.25):
            try:
                with db() as conn:
                    row = conn.execute(
                        "SELECT id FROM backtest_run WHERE finished IS NULL ORDER BY created,id LIMIT 1"
                    ).fetchone()
                if row:
                    self.supervise(row[0])
            except sqlite3.Error:
                self.stop.wait(2)

    def supervise(self, key):
        start = time.monotonic()
        child = None
        try:
            env = {
                k: v
                for k, v in os.environ.items()
                if k
                in ("PATH", "LANG", "BTC_DB", "BTC_HISTORY", "BTC_HISTORY_SHA256", "BTC_GIT_SHA")
            }
            child = subprocess.Popen([sys.executable, "-m", "app.backtest.worker", key], env=env)
            while child.poll() is None:
                if self.stop.wait(0.5):
                    finish(key, "已中断", "服务停止")
                    break
                if time.monotonic() - start > self.timeout:
                    finish(key, "已失败", "任务超时")
                    break
                if fetch(key)["finished"]:
                    break
        except (LookupError, OSError):
            finish(key, "已失败", "进程启动异常")
        finally:
            if child and child.poll() is None:
                child.terminate()
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            finish(key, "已失败", "进程意外退出或内存不足")
