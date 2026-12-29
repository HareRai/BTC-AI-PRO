"""One public WS and one serial REST scheduler per database."""

import fcntl
import gzip
import io
import json
import os
import random
import threading
import time
from collections import Counter, deque

import httpx

from .archive import Archive, boundary, candle, now
from .audit import check_fields
from .market import STEPS, SYMBOL, Invalid, Market, number, timestamp
from .stream import TOPIC, URL, connect, decode

TOPICS = [TOPIC, *[SYMBOL + "@kline_" + i for i in STEPS]]
TTL = {
    "price": 15000,
    "ticker": 120000,
    "premiumIndex": 150000,
    "depth": 90000,
    "trades": 90000,
    "openInterest": 240000,
    "fundingRate": 3600000,
}
PERIOD = {
    "ticker": 40,
    "premiumIndex": 50,
    "depth": 35,
    "trades": 35,
    "openInterest": 120,
    "fundingRate": 900,
}


def disconnect_category(exc, stage):
    """Only fixed public diagnostic categories; never log raw frames/messages."""
    if stage == "parse":
        known = {
            "regression": "forming_volume_regression",
            "boundary": "candle_boundary",
            "timestamp": "market_timestamp",
            "trade timestamp": "trade_timestamp",
            "ack": "subscription_ack",
            "unsubscribed": "unsubscribed_channel",
            "numeric": "market_numeric",
            "range": "market_range",
            "OHLC": "candle_ohlc",
            "abnormal range": "candle_range",
            "response": "business_response",
            "subscription error": "business_response",
            "symbol": "candle_identity_or_shape",
            "candle identity": "candle_identity_or_shape",
            "empty": "market_shape",
            "unexpected topic or empty data": "trade_shape",
            "invalid trade type": "trade_shape",
            "invalid trade": "trade_fields",
            "id": "trade_id",
            "oversize": "frame_size",
        }
        if type(exc) in (Invalid, ValueError) and len(exc.args) == 1 and type(exc.args[0]) is str:
            return known.get(exc.args[0], "invalid_frame")
        if isinstance(exc, json.JSONDecodeError):
            return "frame_json"
        if isinstance(exc, UnicodeError):
            return "frame_encoding"
        if isinstance(exc, (KeyError, TypeError, IndexError, OverflowError)):
            return "frame_shape"
        return "frame_processing"
    if stage == "watchdog":
        return "heartbeat_or_ack_timeout"
    if isinstance(exc, TimeoutError):
        return "transport_timeout"
    return "transport_failure"


def quality(age, ttl):
    if age < -5000 or age > ttl:
        return "stale"
    return "delayed" if age > ttl * 0.75 else "live"


class Collector:
    def __init__(self, engine):
        self.db = Archive(engine)
        self.stop = threading.Event()
        self.changed = threading.Event()
        self.lock = threading.Lock()
        self.cache_lock = threading.Lock()
        self.threads: list[threading.Thread] = []
        self.ws = None
        self.cache: dict[str, dict] = {}
        self.forming: dict[str, dict] = {}
        self.ids: deque = deque(maxlen=2048)
        self.stats: Counter = Counter()
        self.state = "connecting"
        self.pending: set[str] = set(STEPS)
        self.acks: set[str] = set()
        self.last_ping = 0
        self.generation = 0
        self.last_disconnect: dict[str, int | str] | None = None
        self.forming_regression: dict[str, int | str] | None = None
        self.error: dict[str, str] = {}
        self.limited = 0
        self.handle = None
        self.latest: dict[str, int] = {}
        self.due: dict[str, float] = {}
        self.retry: dict[str, float] = {}
        self.rest = Market(httpx.Client(timeout=8), self.observe)

    def observe(self, name, params, status, code, ms):
        if status != 200 or code != 0:
            self.stats["rest_errors"] += 1
        if status in (418, 429) or code == 100410:
            self.limited = now() + 10000
            self.stats["limits"] += 1

    def start(self):
        with self.lock:
            if self.threads:
                return False
            path = os.path.realpath(self.db.engine.url.database)
            self.handle = open(path + ".collector.lock", "a")
            try:
                fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.handle.close()
                return False
            for item in self.db.read("SELECT body FROM snapshots"):
                self.cache[item["name"]] = {**item, "cached": True}
            for target in (self.socket_loop, self.schedule):
                thread = threading.Thread(target=target, daemon=True)
                self.threads.append(thread)
                thread.start()
            return True

    def close(self):
        self.stop.set()
        if self.ws:
            self.ws.close()
        for thread in self.threads:
            thread.join()
        self.rest.client.close()
        if self.handle:
            self.handle.close()

    def accept(self, raw):
        if isinstance(raw, bytes):
            if raw.startswith(b"\x1f\x8b"):
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577)
            if len(raw) > 1048576:
                raise Invalid("oversize")
            raw = raw.decode()
        at = now()
        if raw == "Ping":
            assert self.ws is not None
            self.ws.send("Pong")
            self.last_ping = at
            self.stats["heartbeat"] += 1
            return
        msg = json.loads(raw)
        if not isinstance(msg, dict) or type(msg.get("code")) is not int or msg["code"] != 0:
            raise Invalid("response")
        key = msg.get("id")
        if key is not None and not msg.get("data"):
            if key not in TOPICS or key in self.acks:
                raise Invalid("ack")
            self.acks.add(key)
            self.stats["acks"] += 1
            return
        channel = msg.get("dataType")
        if channel not in self.acks:
            raise Invalid("unsubscribed")
        if channel == TOPIC:
            decode(raw)
            if not msg.get("data"):
                raise Invalid("empty")
            for t in msg["data"]:
                number(t["q"])
                tid = str(t["t"])
                if not tid.isdigit():
                    raise Invalid("id")
                if tid in self.ids:
                    self.stats["duplicates"] += 1
                    continue
                self.ids.append(tid)
                self.publish("price", dict(symbol=SYMBOL, price=t["p"], time=t["T"]), t["T"], "WS")
                self.stats["trades"] += 1
        else:
            i = channel.split("_")[-1]
            if msg.get("s") != SYMBOL or not msg.get("data"):
                raise Invalid("symbol")
            for k in msg["data"]:
                row = candle(
                    i,
                    dict(
                        time=k["T"],
                        open=k["o"],
                        high=k["h"],
                        low=k["l"],
                        close=k["c"],
                        volume=k["v"],
                    ),
                    at,
                    "BingX WS",
                )
                if row["closed"]:
                    continue
                with self.cache_lock:
                    old = self.forming.get(i)
                    if old and old["time"] == row["time"]:
                        if number(row["volume"], zero=True) < number(old["volume"], zero=True):
                            # Fail closed exactly as before. Capture the bounded,
                            # normalized public coordinates under the same lock.
                            # A REST seed and a same-session WS update are not
                            # interchangeable evidence of arrival ordering.
                            previous_source = old.get("source")
                            if previous_source not in ("BingX WS", "BingX REST"):
                                previous_source = "unknown"
                            prior_volume, current_volume = old["volume"], row["volume"]
                            if len(prior_volume) > 80:
                                prior_volume = "oversize"
                            if len(current_volume) > 80:
                                current_volume = "oversize"
                            self.forming_regression = dict(
                                period=i,
                                candle_open=row["time"],
                                prior_received=old["updated"],
                                current_received=row["updated"],
                                prior_source=previous_source,
                                prior_volume=prior_volume,
                                current_volume=current_volume,
                            )
                            raise Invalid("regression")
                        if all(
                            old[x] == row[x] for x in ("open", "high", "low", "close", "volume")
                        ):
                            self.stats["duplicates"] += 1
                    self.forming[i] = row
                    self.stats[i] += 1

    def disconnect_evidence(self):
        with self.cache_lock:
            return None if self.last_disconnect is None else self.last_disconnect.copy()

    def invalidate_socket(self, exc=None, stage="unknown"):
        with self.cache_lock:
            if exc is not None:
                category = disconnect_category(exc, stage)
                self.last_disconnect = dict(
                    session=self.generation,
                    at=now(),
                    stage=stage,
                    category=category,
                    subscriptions=len(self.acks),
                    last_ping=self.last_ping,
                )
                if category == "forming_volume_regression" and self.forming_regression is not None:
                    self.last_disconnect.update(self.forming_regression)
            self.state = "reconnecting"
            self.pending = set(STEPS)
            # Keep the timestamp waterline for late REST responses, but the
            # last WS quote is no longer evidence from a connected session.
            price = self.cache.get("price")
            if price and price.get("source") == "BingX WS":
                self.cache["price"] = {**price, "cached": True}
            self.changed.set()

    def socket_loop(self):
        failures = 0
        while not self.stop.is_set():
            stage = "dial"
            recorded = False
            try:
                with connect(URL, open_timeout=12, close_timeout=2) as ws:
                    with self.cache_lock:
                        self.ws = ws
                        self.generation += 1
                        self.acks = set()
                        self.forming = {}
                        self.forming_regression = None
                        self.pending = set(STEPS)
                        self.last_ping = 0
                        started = now()
                        self.state = "connecting"
                    try:
                        stage = "subscribe"
                        for key in TOPICS:
                            ws.send(json.dumps(dict(id=key, dataType=key, reqType="sub")))
                        while not self.stop.is_set():
                            stage = "receive"
                            raw = ws.recv(timeout=20)
                            stage = "parse"
                            try:
                                self.accept(raw)
                            except (ValueError, KeyError, TypeError, IndexError):
                                self.stats["invalid"] += 1
                                # Never carry a rejected frame into a live session.
                                raise
                            stage = "watchdog"
                            if now() - (self.last_ping or started) > 25000 or (
                                len(self.acks) != len(TOPICS) and now() - started > 20000
                            ):
                                raise TimeoutError("heartbeat/ack")
                            if len(self.acks) == len(TOPICS):
                                with self.cache_lock:
                                    self.state = "connected"
                                if now() - started > 30000:
                                    failures = 0
                    except Exception as exc:
                        # Preserve the first failure before close-handshake code
                        # can replace it with a second transport exception.
                        if not self.stop.is_set():
                            self.invalidate_socket(exc, stage)
                            recorded = True
                        raise
                    finally:
                        # Invalidate before the transport context performs its
                        # potentially blocking close handshake.
                        self.invalidate_socket()
            except Exception as exc:
                if self.stop.is_set():
                    break
                self.stats["disconnects"] += 1
                if not recorded:
                    self.invalidate_socket(exc, stage)
                self.ws = None
                try:
                    self.db.event(
                        "disconnect",
                        dict(reason=type(exc).__name__, evidence=self.disconnect_evidence()),
                    )
                except Exception:
                    self.stats["storage_errors"] += 1
                failures += 1
                self.stop.wait(min(60, 2 ** min(failures, 6)) + random.random())

    def publish(self, name, data, t, source):
        # WS and REST have independent worker threads. Check and replace in
        # one critical section; an older in-flight update must not rewind price.
        # No network or database operations under this lock.
        with self.cache_lock:
            if self.cache.get(name, {}).get("time", 0) > t:
                return
            self.cache[name] = dict(
                name=name, time=t, received=now(), source="BingX " + source, data=data, cached=False
            )
            self.error.pop(name, None)
            self.changed.set()

    def item(self, name):
        x = self.cache.get(name)
        if not x:
            return dict(data=None, state="unavailable", reason=self.error.get(name, "等待首次采集"))
        state = "stale" if x["cached"] else quality(now() - x["time"], TTL[name])
        if name == "premiumIndex" and x["data"]["nextFundingTime"] <= now():
            state = "stale"
        return {**x, "state": state, "reason": self.error.get(name)}

    def snapshot(self, name):
        data = self.rest.get(
            name, **({"limit": 10} if name in ("depth", "trades", "fundingRate") else {})
        )
        row = check_fields(name, data)
        if name == "fundingRate":
            with self.db.engine.begin() as c:
                for r in data:
                    self.db.save("funding", r["fundingTime"], r, c)
        t = {"ticker": "closeTime", "price": "time", "depth": "T", "openInterest": "time"}.get(name)
        stamp = timestamp(row[t], now()) if t else now()
        if name == "trades":
            stamp = max(x["time"] for x in data)
        if name == "premiumIndex" and row.get("time"):
            stamp = timestamp(row["time"], now())
        if name == "openInterest":
            data = None
        item = dict(
            name=name, time=stamp, received=now(), source="BingX REST", data=data, cached=False
        )
        if self.cache.get(name, {}).get("time", 0) <= stamp:
            self.db.save("snapshots", name, item)
            self.publish(name, data, stamp, "REST")

    def reconcile(self, i):
        gen = self.generation
        step = STEPS[i]
        before = boundary(i, now())
        old = self.db.recent(i, before, 1)
        if old and before - old[0]["time"] > step * 490:
            left = old[0]["time"]
            self.db.download(self.rest, i, left, left + step * 480)
            return
        size = 500 if not old else max(4, (before - old[0]["time"]) // step + 2)
        # Retry the entire page once if this HTTP attempt straddled a close.
        # Never commit even a prefix of a page until its tail and overlap agree.
        for attempt in range(2):
            rows, requested, at = self.db.fetch(self.rest, i, limit=size)
            before = boundary(i, at)
            if boundary(i, requested) == before:
                break
            self.db.event("crossed_close", dict(i=i, requested=requested, received=at, end=before))
            if attempt:
                raise Invalid("repeated boundary crossing")
        self.db.ingest(
            self.rest,
            i,
            rows,
            at,
            requested=requested,
            expected_end=before,
            overlap=old[0]["time"] if old else None,
        )
        current = candle(i, max(rows, key=lambda x: x["time"]), at, "BingX REST")
        with self.cache_lock:
            # REST closed history can be stored independently. A response from
            # an old session cannot replace the new session's forming evidence.
            if gen == self.generation and not current["closed"] and self.age(i) > 20000:
                self.forming[i] = current
            self.retry[i] = time.monotonic() + 2
            self.latest[i] = before
            self.changed.set()
            self.error.pop(i, None)
            if gen == self.generation and self.state == "connected" and i in self.pending:
                self.pending.discard(i)
                self.stats["rechecked"] += 1

    def age(self, i):
        return now() - self.forming.get(i, {}).get("updated", 0)

    def status(self):
        disputed = self.db.disputed_intervals()
        # Keep session generation, forming data and recovery state coherent.
        # The archive query above is deliberately outside this memory lock.
        with self.cache_lock:
            price = self.item("price")
            state = self.state
            if now() < self.limited:
                state = "limited"
            elif state == "connected":
                if self.pending:
                    state = "recovering"
                elif disputed or any(
                    self.latest.get(i) != boundary(i, now()) or i in self.error for i in STEPS
                ):
                    state = "gap"
                elif any(self.age(i) > 30000 for i in STEPS) or now() - self.last_ping > 25000:
                    state = "stale"
                elif (
                    any(self.forming.get(i, {}).get("source") != "BingX WS" for i in STEPS)
                    or price.get("source") != "BingX WS"
                ):
                    state = "delayed"
                else:
                    state = price["state"]
            return dict(
                state=state,
                valid=state == "live",
                disputedIntervals=disputed,
                connection=self.state,
                asOf=now(),
                lastPing=self.last_ping,
                session=self.generation,
                subscriptions=len(self.acks),
                pending=sorted(self.pending),
                errors=self.error.copy(),
                stats=dict(self.stats),
            )

    def schedule(self):
        while not self.stop.is_set():
            name = ""
            try:
                at = time.monotonic()
                needed = [
                    i
                    for i in STEPS
                    if self.retry.get(i, 0) <= at
                    and (
                        self.latest.get(i) != boundary(i, now())
                        or self.age(i) > 25000
                        or (i in self.pending and self.state == "connected")
                    )
                ]
                due = [k for k in PERIOD if self.due.get(k, 0) <= at]
                if (
                    self.item("price")["state"] not in ("live", "delayed")
                    and self.due.get("price", 0) <= at
                ):
                    name = "price"
                elif due and (not needed or self.stats["requests"] % 3 == 1):
                    name = min(due, key=lambda k: self.due.get(k, 0))
                elif needed:
                    name = needed[0]
                else:
                    self.stop.wait(0.5)
                    continue
                self.stats["requests"] += 1
                if name in STEPS:
                    self.reconcile(name)
                else:
                    self.due[name] = at + PERIOD.get(name, 8)
                    self.snapshot(name)
                self.db.save("collector", "health", self.status())
                if "price" in self.cache:
                    self.db.save("snapshots", "price", self.cache["price"])
            except Exception as exc:
                self.error[name] = str(exc)[:60] if isinstance(exc, Invalid) else type(exc).__name__
                self.retry[name] = time.monotonic() + 10
                try:
                    self.db.event("error", dict(name=name, reason=self.error[name]))
                except Exception:
                    self.stats["storage_errors"] += 1
                self.stop.wait(1)
