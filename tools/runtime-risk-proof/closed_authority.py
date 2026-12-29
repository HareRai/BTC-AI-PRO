"""Independent, read-only rolling closed authority research; NOT live admission.

Never consumes forming WS K-lines or marks the historical engine live. The
existing live collector, volume fence, strict soak and publication gates remain
unchanged. This experiment can prove a separate data contract, not replace
those gates or qualify executable strategy tickets.
"""
from collections import deque
import json
from types import SimpleNamespace

from app.archive import boundary, equal
from app.market import Invalid, STEPS
from app.strategy.config import DEFAULT as STRATEGY, NAMES
from app.strategy.signals import check_frames, detect
import app.analysis.service as svc
from closed_feed import confirmed_period

BUDGET = 95000
GAP = 3500
MAX_READS = 19


class ClosedAuthority:
    def __init__(self, wall, elapsed):
        self.start = (wall, elapsed)
        self.last = None
        self.reads = deque()
        self.records = {}
        self.ends = {}
        self.failed = False

    def _clock(self, wall, elapsed):
        if (type(wall) is not int or type(elapsed) is not int
                or wall < self.start[0] or elapsed < self.start[1]
                or abs((wall - self.start[0]) - (elapsed - self.start[1])) > 500):
            raise Invalid("clock")

    def _read(self, page, wall, elapsed):
        w, e, r, re = (page[k] for k in ("requested", "requestedElapsed", "received", "receivedElapsed"))
        self._clock(w, e)
        self._clock(r, re)
        self._clock(wall, elapsed)
        if (not w <= r <= wall or not e <= re <= elapsed or r-w > 12000
                or re-e > 10000 or wall-w > BUDGET or elapsed-e > BUDGET):
            raise Invalid("response timing")
        if self.last is not None:
            pw, pe, pr, pre = self.last
            if w-pw < GAP or e-pe < GAP or w <= pr or e < pre:
                raise Invalid("read pace")
        while self.reads and w-self.reads[0][0] >= BUDGET and e-self.reads[0][1] >= BUDGET:
            self.reads.popleft()
        if len(self.reads) >= MAX_READS:
            raise Invalid("rolling read budget")
        self.reads.append((w, e))
        self.last = (w, e, r, re)

    def update(self, period, pair, wall, elapsed):
        try:
            if self.failed or period not in STEPS:
                raise Invalid("invalid or blocked source")
            if not isinstance(pair, list) or len(pair) != 2:
                raise Invalid("missing independent pair")
            if len(self.records) < len(STEPS):
                expected = list(reversed(tuple(STEPS)))[len(self.records)]
                if period != expected or wall-self.start[0] > BUDGET or elapsed-self.start[1] > BUDGET:
                    raise Invalid("initial eight-period budget/order")
            for page in pair:
                self._read(page, wall, elapsed)
            rows = confirmed_period(period, pair, wall)
            latest = boundary(period, wall)
            if period in self.records:
                previous = {json.loads(row[1])["time"]: json.loads(row[1]) for row in self.records[period]}
                current = {json.loads(row[1])["time"]: json.loads(row[1]) for row in rows}
                overlap = previous.keys() & current.keys()
                if (latest <= self.ends[period] or not overlap or
                        self.ends[period]-STEPS[period] not in overlap or
                        any(not equal(previous[t], current[t]) for t in overlap)):
                    raise Invalid("closed overlap revision/gap")
            self.records[period] = rows
            self.ends[period] = latest
        except (ValueError, TypeError, KeyError, IndexError, ArithmeticError):
            self.failed = True
            raise

    def missing(self, wall):
        return [i for i in reversed(tuple(STEPS)) if self.ends.get(i) != boundary(i, wall)]

    def assess(self, wall, elapsed):
        if self.failed:
            raise Invalid("blocked authority")
        self._clock(wall, elapsed)
        if self.missing(wall) or set(self.records) != set(STEPS):
            raise Invalid("not all latest closed windows confirmed")
        # The original historical Engine path and strategy quality/risk filters
        # are used; there is no substitution of a fake live collector status.
        previous = svc.capture
        try:
            svc.capture = lambda *_: (wall, wall, self.records)
            view = svc.Engine().run(
                SimpleNamespace(db=SimpleNamespace(engine=None)), as_of=wall, plot=True
            )
        finally:
            svc.capture = previous
        if check_frames(view, wall, STRATEGY, "历史观察", "历史", svc.DEFAULT.version, quality_only=True):
            raise Invalid("original frame quality gate")
        gate = check_frames(view, wall, STRATEGY, "历史观察", "历史", svc.DEFAULT.version)
        trace = {}
        signals = [] if gate else detect(view, STRATEGY, trace)
        # No side/price/entry/stop/TP/risk size/candidate structures escape.
        return dict(
            mode="confirmed_closed_observation_only",
            as_of=wall,
            ends=self.ends.copy(),
            rows={i: len(self.records[i]) for i in STEPS},
            assessed_families=0 if gate else len(NAMES),
            global_strategy_filter=gate,
            internal_candidate_count=len(signals),
            live_ready=False,
            publish=False,
        )
