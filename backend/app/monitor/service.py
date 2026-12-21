"""One event consumer and one serialized engine. The collector remains the only feed."""

import logging
import random
import threading
from collections import Counter
from time import perf_counter

from sqlalchemy.exc import SQLAlchemyError

from ..archive import now
from ..strategy.config import contract
from ..strategy.lifecycle import PAUSE
from ..strategy.repository import dump, event, records
from ..strategy.service import Scheduler
from .alerts import assess, incident, market_items
from .delivery import dispatch
from .journal import decision, project
from .store import cleanup, put, schedule, transaction


class Monitor(Scheduler):
    def __init__(self, c):
        super().__init__(c)
        with transaction(self.db, False) as sql:
            self.options = schedule(sql)
        self.worker = threading.Thread(target=self.watch, daemon=True)
        self.failures: Counter = Counter()
        self.due = 0
        self.last_watch = 0
        self.sweep = 0
        self.wake = threading.Event()
        self.control = threading.Event()
        c.changed = self.wake
        self.last_close = 0
        self.last_assessment = 0

    def start(self):
        super().start()
        self.worker.start()

    def close(self):
        self.stop.set()
        self.control.set()
        self.wake.set()
        super().close()
        self.worker.join()

    def update(self, options):
        with self.lock:
            at = now()
            with transaction(self.db) as sql:
                put(sql, "schedule", options.model_dump())
                if not options.running and self.options.running:
                    for row in records(sql, at, active=True):
                        if row["last"] != PAUSE:
                            event(sql, row["snapshot"]["id"], at, PAUSE, "用户暂停观察")
                    sql(
                        "UPDATE price_rule SET previous=NULL WHERE enabled AND json_extract(body,'$.mode') IN ('up','down','rise','fall')"
                    )
                    sql("DELETE FROM price_point")
                    sql(
                        "INSERT INTO monitor_run(at,duration,outcome,reason,quality) VALUES(?,0,'skipped','用户暂停','paused')",
                        (at,),
                    )
            self.options = options
            if not options.running:
                self.observed = 0
                self.key = self.assessed = None
                self.reasons = ["监控暂停"]
            self.control.set()
            self.wake.set()

    def run_once(self, reason):
        start = perf_counter()
        with self.lock:
            if self.stop.is_set() or not self.options.running:
                return
            before = self.stats["assessments"]
            cycles = self.stats["cycles"]
            self.tick(journal=decision, deadline=start + self.options.timeout)
            if before != self.stats["assessments"]:
                self.last_assessment = now()
            skipped = self.stats["cycles"] == cycles
            quality = self.c.status()["state"]
            blocked = (
                not self.assessed or bool(self.rejection) or not self.profile or bool(self.reasons)
            )
            if blocked:
                self.stats["blocked"] += 1
            self.failures["strategy"] = 0
            self.failures["risk"] = int(bool(self.rejection))
            self.note(
                start,
                "skipped" if skipped else "success",
                self.reasons[0] if skipped else reason,
                quality,
            )

    def note(self, start, outcome, reason, quality):
        with transaction(self.db) as sql:
            sql(
                "INSERT INTO monitor_run(at,duration,outcome,reason,quality) VALUES(?,?,?,?,?)",
                (now(), round((perf_counter() - start) * 1000, 3), outcome, reason, quality),
            )

    def error(self, kind, exc):
        self.failures[kind] += 1
        self.stats[kind + "_errors"] += 1
        if isinstance(exc, SQLAlchemyError):
            self.failures["database"] += 1
            self.stats["database_errors"] += 1
        if self.failures[kind] in (1, 5, 20):
            logging.warning(dump(dict(at=now(), task=kind, error=type(exc).__name__)))

    def loop(self):
        failures = 0
        while not self.stop.is_set():
            self.control.clear()
            if not self.options.running:
                self.control.wait(5)
                continue
            start = perf_counter()
            delay = float(self.options.seconds)
            try:
                if now() >= self.fetch_at:
                    self.fetch_at = now() + 60000
                    self.contract = None
                    self.contract = contract(self.c.rest.get("contracts"), now())
                    self.fetch_at = now() + 1800000
                close = self.c.latest.get("1m", 0)
                reason = (
                    "close"
                    if close > self.last_close
                    else "market"
                    if self.wake.is_set()
                    else "timer"
                )
                self.wake.clear()
                self.run_once(reason)
                self.last_close = close
                failures = 0
            except Exception as exc:
                with self.lock:
                    self.stats["exceptions"] += 1
                    self.observed = 0
                    self.assessed = self.key = None
                    self.reasons = ["服务异常，暂停发布"]
                    self.error("strategy", exc)
                try:
                    self.note(start, "failed", type(exc).__name__, "unavailable")
                except SQLAlchemyError as db_error:
                    self.error("database", db_error)
                failures += 1
                delay = min(60, 2 ** min(failures, 6)) + random.random()
            self.due = now() + int(delay * 1000)
            if failures:
                self.control.wait(delay)
            else:
                # Coalesce bursts; no invocation more often than once per two seconds.
                self.control.wait(2)
                if not self.control.is_set():
                    self.wake.wait(max(0, delay - 2))

    def observe_feed(self):
        with self.lock:
            with transaction(self.db) as sql:
                project(sql)
                if self.options.running:
                    started = now()
                    health = self.c.status()
                    items = market_items(self.c)
                    # Compare exchange timestamps against the local UTC clock after all reads.
                    # Do not move the clock forward to match a future exchange timestamp.
                    at = now()
                    stale_samples = assess(sql, at, self.c, self, health, self.failures, items)
                    incident(
                        sql,
                        at,
                        health["state"],
                        "策略监控超时",
                        at > self.due + 10000 if self.due else False,
                        4,
                        "计划时间后 10 秒",
                        self.due,
                        "system",
                    )
                else:
                    at = now()
                if at >= self.sweep:
                    cleanup(sql, at, self.options.retention_days)
                    self.sweep = at + 60000
            if self.options.running:
                price = items["price"]
                stamp = price.get("time")
                self.stats["watch_samples"] += 1
                if stamp is not None and stamp > at:
                    self.stats["watch_future_quotes"] += 1
                if (
                    stamp is not None
                    and started < stamp <= at
                    and price["state"] == "live"
                    and not price.get("reason")
                ):
                    self.stats["watch_new_live_quotes"] += 1
                    self.stats["watch_new_live_quote_stale"] += int("price" in stale_samples)
                if at < started:
                    self.stats["watch_clock_regressions"] += 1
            self.failures["task"] = self.failures["database"] = 0
            self.last_watch = at
        try:
            dispatch(self.db, at)
            self.failures["notify"] = 0
        except Exception as exc:
            self.error("notify", exc)

    def watch(self):
        while not self.stop.is_set():
            try:
                self.observe_feed()
            except Exception as exc:
                self.error("task", exc)
            self.stop.wait(
                1
                if not self.failures["task"]
                else min(30, 2 ** min(self.failures["task"], 5)) + random.random()
            )
