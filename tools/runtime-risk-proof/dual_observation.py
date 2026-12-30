"""Explicit separate strategy-input admission experiment.

The trade socket never subscribes to forming candles. Independently verified
closed REST windows remain the only candle authority; exact cross-period
comparison cannot create, replace, or repair any input. The original quote
parser, ordering, freshness, REST, risk and strategy checks remain in force.
"""
import json

import live_core as core
from app.market import Invalid, STEPS
from app.strategy.config import DEFAULT
from cross_period_coherence import require_nested
from live_observation import Observation

MODE = "closed-dual-v1"


class DualObservation(Observation):
    required_topics = (core.TOPIC,)

    def reset(self):
        super().reset()
        self._coherence_key = None
        self._coherence_valid = False

    def accept(self, raw):
        if not isinstance(raw, str):
            raise Invalid("oversize/shape")
        if raw != "Ping":
            msg = json.loads(raw)
            if not isinstance(msg, dict):
                raise Invalid("response")
            if msg.get("id") is not None:
                if (msg["id"] != core.TOPIC or msg.get("data") not in (None, [])
                        or msg.get("dataType") not in (None, "", core.TOPIC)):
                    raise Invalid("ack")
            elif msg.get("dataType") != core.TOPIC:
                # Unsolicited forming data is a protocol fault, not ignored.
                raise Invalid("unsubscribed")
        super().accept(raw)

    def reconciled(self, session, period, pair):
        self._coherence_key = None
        self._coherence_valid = False
        return super().reconciled(session, period, pair)

    def status(self):
        at = core.now()
        with self.cache_lock:
            price = self.item("price")
            state = self.state
            disputed = self.db.disputed_intervals()
            if at < self.limited:
                state = "limited"
            elif state == "connected":
                if (self.acks != set(self.required_topics) or self.pending
                        or self.volume_fence or self.volume_fence_blocked
                        or self.forming or self.forming_regression is not None):
                    state = "recovering"
                elif (disputed or set(self.records) != set(STEPS) or
                      any(self.latest.get(p) != core.boundary(p, at) or p in self.error
                          for p in STEPS)):
                    state = "gap"
                elif not self.last_ping or not 0 <= at-self.last_ping <= 25000:
                    state = "stale"
                elif (price.get("source") != "BingX WS" or price.get("reason")
                      or not 0 <= at-price["time"] <= DEFAULT.freshness
                      or not 0 <= at-price["received"] <= DEFAULT.freshness):
                    state = "stale"
                else:
                    # Immutable verified rows are replaced only by reconciled.
                    # Every reconciliation invalidates this witness. Boundary
                    # and dual-clock checks precede use of the cached result.
                    key = tuple((p, id(self.records[p]), self.latest[p]) for p in STEPS)
                    if self._coherence_key != key:
                        self._coherence_key = key
                        try:
                            require_nested(self.records, at)
                            self._coherence_valid = True
                        except (ValueError, TypeError, KeyError, ArithmeticError):
                            self._coherence_valid = False
                    state = price["state"] if self._coherence_valid else "closed_coherence"
            return dict(state=state, valid=state == "live", disputedIntervals=disputed,
                        connection=self.state, asOf=at, lastPing=self.last_ping,
                        session=self.generation, subscriptions=len(self.acks),
                        pending=sorted(self.pending), errors=self.error.copy(),
                        stats=dict(self.stats))
