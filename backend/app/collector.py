"""One public WS and one serial REST scheduler per database."""

import fcntl
import gzip
import io
import json
import os
import random
import threading
import time
from collections import Counter, OrderedDict
from decimal import Decimal

import httpx

from .archive import Archive, boundary, candle, equal, now
from .audit import check_fields
from .market import STEPS, SYMBOL, Invalid, Market, number, timestamp
from .quote_order import TradeOrder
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


# Actual BingX 5m/15m/30m/1h close revisions: early independent pairs
# disagreed, later pairs agreed. The minimum is not exchange finality.
MEASURED_SETTLEMENT_PERIODS = ("5m", "15m", "30m", "1h")
MEASURED_SETTLE_MS = 22000


def settlement_wait(period: str, at: int) -> int:
    if period not in MEASURED_SETTLEMENT_PERIODS:
        return 0
    return max(0, boundary(period, at) + MEASURED_SETTLE_MS - at)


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
            "conflicting trade ID": "trade_id_conflict",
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
        self.cache_lock = threading.RLock()
        self.threads: list[threading.Thread] = []
        self.ws = None
        self.cache: dict[str, dict] = {}
        self.forming: dict[str, dict] = {}
        self.ids: OrderedDict[str, tuple[int, Decimal, Decimal]] = OrderedDict()
        self.trade_order = TradeOrder()
        self.stats: Counter = Counter()
        self.state = "connecting"
        self.pending: set[str] = set(STEPS)
        self.acks: set[str] = set()
        self.last_ping = 0
        self.generation = 0
        self.last_disconnect: dict[str, int | str] | None = None
        self.forming_regression: dict[str, int | str] | None = None
        # Coordinates only: rejected forming values never enter the archive.
        # This fence is separate from the socket generation and survives it.
        self.volume_fence: dict[tuple[str, int], int] = {}
        self.volume_fence_blocked = False
        self.volume_quiet_until = 0.0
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
            try:
                fences = self.db.read("SELECT body FROM collector WHERE name=?", "volume_fence_v1")
                if len(fences) > 1:
                    raise Invalid("volume fence duplicate")
                if fences:
                    self.restore_volume_fence(fences[0])
            except Exception:
                self.volume_fence_blocked = True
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
            # One received batch is a single coherent observation. A strategy
            # reader cannot see a partial batch before a later equal-time row.
            with self.cache_lock:
                try:
                    for t in msg["data"]:
                        tid = t["t"]
                        if not isinstance(tid, str) or not tid.isdigit() or len(tid) > 80:
                            raise Invalid("id")
                        record = (t["T"], number(t["p"]), number(t["q"]))
                        if tid in self.ids:
                            if self.ids[tid] != record:
                                raise Invalid("conflicting trade ID")
                            self.stats["duplicates"] += 1
                            continue
                        self.ids[tid] = record
                        if len(self.ids) > 2048:
                            self.ids.popitem(last=False)
                        self.publish(
                            "price", dict(symbol=SYMBOL, price=t["p"], time=t["T"]), t["T"], "WS"
                        )
                        self.stats["trades"] += 1
                except (ValueError, KeyError, TypeError, IndexError):
                    # Revoke the quote before releasing the reader lock. The
                    # surrounding socket loop retains its usual fault teardown.
                    if "price" in self.cache:
                        self.cache["price"] = {**self.cache["price"], "cached": True}
                    self.changed.set()
                    raise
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

    def record_volume_incident(self, period, opening, receipt, *, restored=False):
        # Called under cache_lock (or during startup, before workers exist).
        if (
            type(period) is not str
            or period not in STEPS
            or type(opening) is not int
            or type(receipt) is not int
            or opening < 1500000000000
            or opening > 9999999999999
            or boundary(period, opening) != opening
            or not opening <= receipt < opening + STEPS[period]
        ):
            self.volume_fence_blocked = True
            return
        key = (period, opening)
        if key not in self.volume_fence and len(self.volume_fence) >= 16:
            self.volume_fence_blocked = True
            return
        if receipt > self.volume_fence.get(key, 0):
            self.volume_fence[key] = receipt
            # For a new fault use the local monotonic clock as well as wall
            # time. A forward wall-clock adjustment must not shorten quiet.
            remaining = max(0.0, min(300.0, (receipt + 300000 - now()) / 1000))
            if not restored:
                remaining = 300.0
            self.volume_quiet_until = max(self.volume_quiet_until, time.monotonic() + remaining)

    def restore_volume_fence(self, row):
        if (
            not isinstance(row, dict)
            or set(row) != {"kind", "blocked", "incidents"}
            or row["kind"] != "volume_fence_v1"
            or type(row["blocked"]) is not bool
            or not isinstance(row["incidents"], list)
            or len(row["incidents"]) > 16
        ):
            self.volume_fence_blocked = True
            return
        self.volume_fence_blocked = row["blocked"]
        for incident in row["incidents"]:
            if not isinstance(incident, list) or len(incident) != 3:
                self.volume_fence_blocked = True
                return
            before = len(self.volume_fence)
            self.record_volume_incident(*incident, restored=True)
            if len(self.volume_fence) != before + 1:
                self.volume_fence_blocked = True
                return

    def volume_wait_seconds_locked(self):
        # cache_lock is held by the caller. Do not dial while any affected
        # bar is still forming or the existing incident cooldown is active.
        # A malformed/unpersistable fence cannot authorize a new WS session.
        if self.volume_fence_blocked:
            return 30.0
        if not self.volume_fence:
            return 0.0
        deadline = max(
            max(receipt + 300000, opening + STEPS[period])
            for (period, opening), receipt in self.volume_fence.items()
        )
        return max(0.0, (deadline - now()) / 1000, self.volume_quiet_until - time.monotonic())

    def wait_for_volume_quiet(self):
        while not self.stop.is_set():
            with self.cache_lock:
                remaining = self.volume_wait_seconds_locked()
                if remaining <= 0:
                    return True
                if self.state != "reconnecting":
                    self.state = "reconnecting"
                    self.pending = set(STEPS)
                    self.changed.set()
            # No WS connect or HTTP I/O during this wait. The separate
            # serial scheduler may still maintain independently dated history.
            self.stop.wait(min(30.0, remaining))
        return False

    def persist_volume_fence(self):
        # Rare fault/clear only; serialize database state with the generation
        # fence. No network I/O under cache_lock. A storage failure blocks live.
        try:
            self.db.save(
                "collector",
                "volume_fence_v1",
                dict(
                    kind="volume_fence_v1",
                    blocked=self.volume_fence_blocked,
                    incidents=[[i, t, r] for (i, t), r in self.volume_fence.items()],
                ),
            )
            return True
        except Exception:
            self.volume_fence_blocked = True
            self.stats["storage_errors"] += 1
            return False

    def recover_volume_incident(self, i, opening, prior, generation):
        # Two genuinely independent, exact-window, post-close public reads.
        # One bounded coordinate per scheduler turn; no extra application-level
        # retries beyond the existing paced Market client. No suspect OHLCV
        # or previous-generation evidence is reused.
        with self.cache_lock:
            if self.volume_wait_seconds_locked() > 0:
                return False
        if now() < max(prior + 300000, opening + STEPS[i]):
            return False
        params = dict(startTime=opening, endTime=opening + STEPS[i] - 1, limit=1)
        first, requested, received = self.db.fetch(self.rest, i, **params)
        a = self.db.verified(i, first, requested, received)
        if (
            len(first) != 1
            or len(a) != 1
            or a[0]["time"] != opening
            or requested < max(prior + 300000, opening + STEPS[i])
        ):
            raise Invalid("volume recovery first")
        second, started, finished = self.db.fetch(self.rest, i, **params)
        b = self.db.verified(i, second, started, finished)
        if (
            len(second) != 1
            or len(b) != 1
            or b[0]["time"] != opening
            or started < received
            or not equal(a[0], b[0])
        ):
            raise Invalid("volume recovery mismatch")
        # Archive keeps its existing independent dispute/revision protocol;
        # never bypass it, even when the immediate exact pair agrees.
        self.db.ingest(
            self.rest,
            i,
            second,
            finished,
            requested=started,
            expected_start=opening,
            expected_end=opening + STEPS[i],
        )
        with self.cache_lock:
            key = (i, opening)
            if (
                self.generation != generation
                or self.state != "connected"
                or self.forming_regression is not None
                or self.volume_fence_blocked
                or self.volume_fence.get(key) != prior
            ):
                return False
            self.volume_fence.pop(key)
            self.pending.add(i)
            if not self.persist_volume_fence():
                self.volume_fence[key] = prior
                return False
            self.stats["volume_recovered"] += 1
            self.changed.set()
            return True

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
                if category == "forming_volume_regression":
                    if self.forming_regression is None:
                        self.volume_fence_blocked = True
                    else:
                        self.last_disconnect.update(self.forming_regression)
                        self.record_volume_incident(
                            self.forming_regression["period"],
                            self.forming_regression["candle_open"],
                            self.forming_regression["current_received"],
                        )
                    self.persist_volume_fence()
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
            # Close the rejected generation completely before waiting. The
            # previous implementation immediately redialed, accumulating
            # fresh bad coordinates throughout the five-minute quarantine.
            if not self.wait_for_volume_quiet():
                break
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
            old = self.cache.get(name, {})
            if name == "price" and source == "WS":
                was_ambiguous = self.trade_order.ambiguous
                if not self.trade_order.observe(t, data["price"]):
                    if self.trade_order.ambiguous and not was_ambiguous:
                        self.stats["trade_order_conflicts"] += 1
                        self.changed.set()
                    return
            if old.get("time", 0) > t:
                return
            if (
                name == "price"
                and source == "REST"
                and old.get("source") == "BingX WS"
                and old.get("time") == t
                and not old.get("cached")
            ):
                # Equal-time REST cannot replace a current WS witness or
                # clear a trade ambiguity. No cross-channel ordering inferred.
                return
            self.cache[name] = dict(
                name=name, time=t, received=now(), source="BingX " + source, data=data, cached=False
            )
            self.error.pop(name, None)
            self.changed.set()

    def item(self, name):
        with self.cache_lock:
            x = self.cache.get(name)
            if not x:
                return dict(
                    data=None, state="unavailable", reason=self.error.get(name, "等待首次采集")
                )
            state = "stale" if x["cached"] else quality(now() - x["time"], TTL[name])
            reason = self.error.get(name)
            if name == "price" and self.trade_order.ambiguous:
                state, reason = "stale", "quote_order_ambiguity"
            if name == "premiumIndex" and x["data"]["nextFundingTime"] <= now():
                state = "stale"
            return {**x, "state": state, "reason": reason}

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
        with self.cache_lock:
            gen = self.generation
            # Inspect a stable coordinate snapshot before starting any HTTP.
            eligible = [
                (opening, receipt)
                for (period, opening), receipt in self.volume_fence.items()
                if period == i and now() >= max(receipt + 300000, opening + STEPS[i])
            ]
            connected = self.state == "connected" and not self.volume_fence_blocked
        if connected and eligible:
            opening, receipt = min(eligible)
            self.recover_volume_incident(i, opening, receipt, gen)
            self.retry[i] = time.monotonic() + 2
            return
        step = STEPS[i]
        stamp = now()
        delay = settlement_wait(i, stamp)
        if delay:
            # Do not block the serial worker: other eligible periods and
            # metadata can progress. The original latest-close gate stays shut.
            self.retry[i] = time.monotonic() + delay / 1000
            return
        before = boundary(i, stamp)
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
        if settlement_wait(i, requested):
            raise Invalid("close settlement floor")
        if i in MEASURED_SETTLEMENT_PERIODS and (not old or old[0]["time"] != before - step):
            # Existing archive checks for overlap/revisions still run. A new
            # latest close also needs an independent exact tail witness; no
            # late single page, aggregation, or WS forming snapshot can
            # stand in for it. Never ingest a prefix of a rejected page.
            first = self.db.verified(i, rows, requested, at)
            if first[-1]["end"] != before:
                raise Invalid("close settlement missing tail")
            check, started, finished = self.db.fetch(
                self.rest, i, startTime=before - step, endTime=before - 1, limit=1
            )
            again = self.db.verified(i, check, started, finished)
            if (
                len(check) != 1
                or len(again) != 1
                or again[0]["time"] != before - step
                or started <= at
                or started - requested < 2500
                or boundary(i, started) != before
                or boundary(i, finished) != before
                or settlement_wait(i, started)
                or not equal(first[-1], again[0])
            ):
                raise Invalid("close settlement mismatch")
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
            if (
                gen == self.generation
                and self.state == "connected"
                and i in self.pending
                and not any(key[0] == i for key in self.volume_fence)
                and not self.volume_fence_blocked
                and self.forming_regression is None
            ):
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
                if (
                    self.pending
                    or self.volume_fence
                    or self.volume_fence_blocked
                    or self.forming_regression is not None
                ):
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
                with self.cache_lock:
                    volume_fence = dict(self.volume_fence)
                    volume_fence_blocked = self.volume_fence_blocked
                    volume_quiet = self.state != "connected" and bool(
                        volume_fence or volume_fence_blocked
                    )
                needed = [
                    i
                    for i in STEPS
                    if self.retry.get(i, 0) <= at
                    and not settlement_wait(i, now())
                    and (
                        self.latest.get(i) != boundary(i, now())
                        or (not volume_quiet and self.age(i) > 25000)
                        or (
                            i in self.pending
                            and self.state == "connected"
                            and not volume_fence_blocked
                            and (
                                not any(k[0] == i for k in volume_fence)
                                or any(
                                    k[0] == i and now() >= max(r + 300000, k[1] + STEPS[i])
                                    for k, r in volume_fence.items()
                                )
                            )
                        )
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
