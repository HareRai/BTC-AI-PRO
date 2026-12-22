"""One serialized scheduler. No generation from HTTP requests."""

import threading
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal as D
from time import perf_counter

from ..analysis.service import Engine, fingerprint
from ..archive import boundary, now
from .config import DEFAULT, NAMES, RISK_VERSION, Profile, contract
from .continuity import invalidation
from .engine import choose, market_check
from .lifecycle import PAUSE, PENDING, TERMINAL, advance, observe
from .repository import dump, event, publish, records, watermark
from .signals import admit, detect, explain_gate
from .validation import PublicationError, publication


class Scheduler:
    def __init__(self, c, p=DEFAULT):
        self.c = c
        self.db = c.db.engine
        self.p = p
        self.engine = Engine()
        self.profile: Profile | None = None
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.stats: Counter = Counter()
        self.contract: dict | None = None
        self.fetch_at = 0
        self.key = None
        self.analysis: dict = {}
        self.signals: list = []
        self.detector_trace: dict = {}
        self.assessment_trace: dict = {}
        self.reasons = ["等待首次行情"]
        self.observed = 0
        self.elapsed = 0.0
        self.rejection: dict | None = None
        self.assessed = None
        self.generation = None

    def configure(self, profile):
        with self.lock:
            if profile == self.profile:
                return
            with self.db.begin() as conn:
                sql = conn.exec_driver_sql
                sql("BEGIN IMMEDIATE")
                at = now()
                for r in records(sql, at, active=True):
                    event(sql, r["snapshot"]["id"], at, "已失效", "风险设置变更")
            self.rejection = None
            self.profile = profile
            self.assessed = None
            self.reasons = ["等待重新核验"]

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join()

    def loop(self):
        while not self.stop.is_set():
            try:
                if now() >= self.fetch_at:
                    self.fetch_at = now() + 60000
                    self.contract = None
                    data = self.c.rest.get("contracts")
                    self.contract = contract(data, now())
                    self.fetch_at = now() + 1800000
                self.tick()
            except Exception as exc:
                self.stats["exceptions"] += 1
                self.stats[type(exc).__name__] += 1
                self.reasons = ["服务异常，暂停发布"]
                self.observed = 0
                self.key = None
            self.stop.wait(2)

    def refresh(self, status):
        with self.db.connect() as conn:
            mark = watermark(conn.exec_driver_sql)
        key = (mark, self.p.version, boundary("1m", now()), status["session"])
        if self.key == key and mark[1]:
            self.stats["hits"] += 1
            return mark
        # capture can materialize dirty rows. A second clean read makes the
        # before/after guard independent of concurrent analysis API callers.
        if not mark[1]:
            self.engine.run(self.c)
            with self.db.connect() as conn:
                mark = watermark(conn.exec_driver_sql)
        a = self.engine.run(self.c, plot=True)
        with self.db.connect() as conn:
            end = watermark(conn.exec_driver_sql)
        if not mark[1] or end != mark:
            raise ValueError("行情版本竞争")
        self.analysis = a
        self.signals = []
        self.detector_trace = {}
        reason = admit(a, now(), self.p, quality_only=True)
        if reason:
            self.key = (
                (mark, self.p.version, boundary("1m", a["as_of"]), status["session"])
                if a["freshness"] == "live"
                else None
            )
            self.stats["blocked_windows"] += 1
            raise ValueError(reason)
        self.signals = detect(a, self.p, self.detector_trace)
        self.stats.update(NAMES)
        self.stats["assessments"] += 1
        self.stats["candidates"] += len(self.signals)
        for signal in self.signals:
            self.stats["候选/" + signal["name"]] += 1
        self.key = (mark, self.p.version, boundary("1m", a["as_of"]), status["session"])
        return mark

    def tick(self, *, journal=None, deadline=None):
        with self.lock:
            start = perf_counter()
            status = self.c.status()
            at = now()
            mark = None
            published = None
            ticket = None
            reasons = []
            trace = self.assessment_trace
            quote = {}
            key = None
            ok = False
            try:
                if not status["valid"]:
                    raise ValueError("行情暂停 · " + status["state"])
                mark = self.refresh(status)
                a = self.analysis
                at = now()
                quote = self.c.item("price")
                market_check(a, quote, self.contract, at, self.p)
                ok = True
                key = (self.key, self.profile)
                if self.assessed != key:
                    funding = self.funding(at)
                    trace = deepcopy(self.detector_trace)
                    ticket, reasons = choose(
                        a,
                        self.signals,
                        quote,
                        self.contract,
                        at,
                        self.profile,
                        self.p,
                        funding,
                        trace,
                    )
                else:
                    reasons = self.reasons
            except ValueError as exc:
                reasons = [str(exc)]
            with self.db.begin() as conn:
                sql = conn.exec_driver_sql
                sql("BEGIN IMMEDIATE")
                stamp = now()
                if ok:
                    current = self.c.item("price")
                    latest = self.c.status()
                    if (
                        watermark(sql) != mark
                        or not latest["valid"]
                        or status["session"] != latest["session"]
                        or current["data"] != quote["data"]
                        or boundary("1m", stamp) != boundary("1m", at)
                        or stamp - quote["time"] > self.p.freshness
                    ):
                        self.stats["races"] += 1
                        self.reasons = ["行情变化，等待复核"]
                        self.assessed = None
                        return
                if self.generation != status["session"] or stamp - self.observed > 10000:
                    for r in records(sql, stamp, active=True):
                        if r["last"] != PAUSE:
                            event(
                                sql,
                                r["snapshot"]["id"],
                                stamp,
                                PAUSE,
                                "启动或监控中断，期间时序未知",
                            )
                self.monitor(sql, stamp, ok, quote, reasons, mark)
                if not ok or key != self.assessed:
                    self.rejection = None
                if ok and key != self.assessed:
                    sql(
                        "INSERT OR IGNORE INTO strategy_config VALUES(?,?)",
                        (self.p.version, dump(dict(parameters=asdict(self.p), risk=RISK_VERSION))),
                    )
                    for s in self.signals:
                        cid = fingerprint([s, self.p.version])
                        inserted = sql(
                            "INSERT OR IGNORE INTO strategy_candidate VALUES(?,?,?)",
                            (
                                cid,
                                stamp,
                                dump(
                                    dict(
                                        s,
                                        config=self.p.version,
                                        as_of=a["as_of"],
                                        inputs={i: f["input_hash"] for i, f in a["frames"].items()},
                                    )
                                ),
                            ),
                        )
                        self.stats["duplicates"] += int(not inserted.rowcount)
                    if ticket and mark:
                        try:
                            publication(
                                ticket,
                                self.signals,
                                a,
                                self.profile,
                                self.p,
                                stamp,
                                current,
                                self.contract,
                                created=at,
                                funding=funding,
                            )
                        except PublicationError as exc:
                            self.rejection = exc.detail
                            reasons.append(str(exc))
                            explain_gate(
                                trace, ticket.get("name"), ticket.get("side"), "rejected", str(exc)
                            )
                            self.stats["rejected"] += 1
                        else:
                            ticket["revision"] = mark[2:]
                            deny = publish(
                                sql, ticket, records(sql, stamp, active=True), self.profile, stamp
                            )
                            if deny:
                                reasons.append(deny)
                                explain_gate(
                                    trace, ticket.get("name"), ticket.get("side"), "rejected", deny
                                )
                            else:
                                published = ticket
                                explain_gate(
                                    trace,
                                    ticket.get("name"),
                                    ticket.get("side"),
                                    "published",
                                    "调度器已发布过计划；以当前生命周期为准",
                                )
                                self.stats["published"] += 1
                if journal:
                    journal(sql, self, stamp, ok, reasons, published)
                if deadline is not None and (perf_counter() >= deadline or self.stop.is_set()):
                    raise TimeoutError("取消本轮写入")
            self.assessment_trace = trace if ok else {}
            if ok:
                self.assessed = key
            else:
                self.assessed = None
            self.stats["cycles"] += 1
            if reasons:
                self.stats["watch"] += 1
                self.stats.update(reasons)
            self.observed = stamp
            self.generation = status["session"]
            self.reasons = reasons
            self.elapsed = round((perf_counter() - start) * 1000, 3)

    def funding(self, at):
        item = self.c.item("premiumIndex")
        actual = self.c.db.read("SELECT body FROM funding WHERE t<=? ORDER BY t DESC LIMIT 1", at)
        return dict(
            indicative=item["data"]["lastFundingRate"] if item["state"] == "live" else None,
            settlement=item["data"]["nextFundingTime"] if item["state"] == "live" else None,
            settled=actual[0] if actual else None,
            future=None,
        )

    def monitor(self, sql, at, ok, quote, reasons, mark):
        for r in records(sql, at, active=True):
            t = r["snapshot"]
            prev = r["last"]
            note = "行情观察，非成交"
            if at >= t["expires"]:
                state = "已过期"
            elif t["config"] != self.p.version or (mark and list(mark[2:]) != t["revision"]):
                state, note = "已失效", "版本修订，重新核验"
            elif (
                not ok
                and self.c.state == "connected"
                and self.c.status()["state"] == "gap"
                and not self.c.db.disputed_intervals()
                and not self.c.error
                and self.c.item("price")["state"] == "live"
            ):
                # Ordinary REST close reconciliation: track prints only, never confirm entry.
                x = D(str(self.c.item("price")["data"]["price"]))
                state = advance(t, prev, at, x, x)
            elif not ok:
                note = "、".join(reasons)
                state = "已失效" if "冲突" in note or "极端" in note else PAUSE
            elif not self.profile:
                state = PAUSE
            else:
                frames = self.analysis["frames"]
                f = frames["5m"]
                t["entered"] = r["updated"]
                bar = {**f["candles"][-1], **f["indicators"], "trend": f["trend"]["direction"]}
                x = D(str(quote["data"]["price"]))
                minute = frames["1m"]["candles"][-1]
                state = observe(t, prev, at, x, bar, minute, r["updated"])
                reason = invalidation(t, frames, self.p)
                rank = max(D(str(v["volatility"]["rank"])) for v in frames.values())
                if rank * 100 >= self.profile.max_rank:
                    reason = "超过用户波动上限"
                if reason and state not in TERMINAL:
                    if prev not in PENDING and state != prev:
                        event(sql, t["id"], at, state, "失效时的行情观察，非成交")
                        self.stats["events"] += 1
                    state, note = "已失效", reason
                if state == "已失效" and not reason:
                    note = "价格越过偏离上限或止损边界"
                if state == "事件顺序不确定":
                    note = "监控中断或多处触价，无法判定先后"
            if state != prev:
                if state == "已失效":
                    if prev in PENDING:
                        note = "取消待入场计划 · " + note
                    else:
                        note = "停止后续观察，保留原事件，未推断成交或平仓 · " + note
                event(sql, t["id"], at, state, note)
                self.stats["events"] += 1

    def summary(self):
        at = now()
        status = self.c.status()
        with self.db.connect() as conn:
            current = watermark(conn.exec_driver_sql)
        ready = bool(
            self.key
            and self.key == (current, self.p.version, boundary("1m", at), status["session"])
            and status["valid"]
            and 0 <= at - self.observed <= 10000
            and self.assessed == (self.key, self.profile)
            and self.contract
            and 0 <= at - self.contract["checked"] <= 3600000
            and 0 <= at - self.c.item("price")["time"] <= self.p.freshness
        )
        a = self.analysis
        return dict(
            ready=ready,
            as_of=self.observed,
            config=self.p.version,
            connection=status["state"],
            direction=a.get("direction")
            if self.key and self.key[0] == current and status["valid"]
            else None,
            regime=a["frames"]["4h"]["market_regime"]
            if self.key and self.key[0] == current and status["valid"]
            else None,
            reasons=self.reasons or ([] if ready else ["等待行情复核"]),
            blocks=([self.rejection] if self.rejection else [])
            + [
                dict(stage="strategy" if ready else "admission", reason=x, blocking=True)
                for x in self.reasons
            ],
            candidates=self.signals if ready else [],
            configured=self.profile is not None,
            elapsed=self.elapsed,
            stats=dict(self.stats),
        )
