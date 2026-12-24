"""Isolated session admission experiment, not a mobile strategy publisher.

The transport must deliver actual public WS frames and independently observed
REST pages in the same foreground connection. This module never opens a socket
or accepts a caller-provided readiness flag, computed quote or strategy ticket.
Original collector parsing and readiness predicates are extracted verbatim.
"""
from collections import Counter, deque
from copy import deepcopy
from types import SimpleNamespace
import threading
import zlib

import live_core as core
from app.market import Invalid, STEPS
from app.strategy.config import DEFAULT
from closed_feed import confirmed_period


class Observation(core.Core):
    def __init__(self):
        self.generation = 0
        self.state = "disconnected"
        self.db = SimpleNamespace(disputed_intervals=lambda: sorted(self.disputed))
        self.changed = threading.Event()
        self.ws = None
        self.reset()

    def reset(self):
        self.acks = set()
        self.forming = {}
        self.pending = set(STEPS)
        self.last_ping = 0
        self.limited = 0
        self.cache = {}
        self.error = {}
        self.latest = {}
        self.records = {}
        self.disputed = set()
        self.ids = deque(maxlen=2048)
        self.stats = Counter()
        self.started = 0

    def opened(self, send):
        self.reset()
        self.generation += 1
        self.started = core.now()
        self.state = "connecting"
        self.ws = SimpleNamespace(send=send)
        return self.generation

    def closed(self, session):
        if session == self.generation:
            self.reset()
            self.state = "disconnected"
            self.ws = None

    def feed(self, session, raw):
        # A late callback must never contribute to a new session.
        if session != self.generation or self.ws is None:
            return False
        try:
            if not isinstance(raw, (str, bytes)) or len(raw) > 1048576:
                raise Invalid("oversize/shape")
            if self.state == "connecting" and core.now() - self.started > 20000:
                raise Invalid("ack deadline")
            if core.now() - (self.last_ping or self.started) > 25000:
                raise Invalid("heartbeat deadline")
            self.accept(raw)
            if len(self.acks) == len(core.TOPICS):
                self.state = "connected"
            return True
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError, EOFError, zlib.error):
            self.closed(session)
            return False

    def reconciled(self, session, period, pair):
        if (session != self.generation or self.state != "connected" or self.ws is None
            or period not in STEPS):
            return False
        at = core.now()
        try:
            if any(page["requested"] < self.started for page in pair):
                raise Invalid("previous session")
            records = confirmed_period(period, pair, at)
        except (ValueError, KeyError, TypeError, ArithmeticError):
            self.records.pop(period, None)
            self.latest.pop(period, None)
            self.pending.add(period)
            self.disputed.add(period)
            return False
        self.records[period] = records
        self.latest[period] = core.boundary(period, at)
        self.pending.discard(period)
        self.disputed.discard(period)
        return True

    def rate_limited(self, session):
        if session == self.generation and self.ws is not None:
            # Discard the whole session; REST reads must start afresh later.
            self.closed(session)

    def capture(self, session):
        """Only a current independent live observation, never a published ticket."""
        at = core.now()
        status = self.status()
        quote = self.item("price")
        if session != self.generation or self.ws is None or not status["valid"]:
            return {"ready": False, "reason": status["state"], "publish": False}
        # Preserve the original compound gate exactly. Only expose a bounded,
        # human-readable diagnostic from the same validated inputs.
        if (set(self.records) != set(STEPS)
            or quote.get("source") != "BingX WS" or quote.get("reason")
            or not 0 <= at - quote["time"] <= DEFAULT.freshness):
            if set(self.records) != set(STEPS):
                detail="收盘历史周期未完整核验"
            elif quote.get("source") != "BingX WS" or quote.get("reason"):
                detail="未取得有效实时逐笔成交"
            else:
                age=at-quote["time"]
                detail=(f"逐笔成交时间比采集时间晚 {-age} 毫秒，禁止使用未来报价"
                        if age<0 else f"逐笔成交已过去 {age} 毫秒，超过 {DEFAULT.freshness//1000} 秒策略时效")
            return {"ready": False, "reason": "quote/history gate", "detail":detail, "publish": False}
        return {"ready": True, "at": at, "session": session,
                "records": deepcopy(self.records), "quote": deepcopy(quote),
                "publish": False}
