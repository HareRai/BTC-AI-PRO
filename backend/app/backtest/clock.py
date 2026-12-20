"""Historical closes only. Stream indicators and bound structural history."""

from decimal import Decimal as D

from ..analysis.alignment import combine
from ..analysis.config import DEFAULT, VERSION
from ..analysis.indicators import Series
from ..analysis.regime import evaluate
from ..analysis.service import fingerprint
from ..archive import boundary
from ..market import STEPS, SYMBOL, Invalid
from ..strategy.config import specification
from ..strategy.continuity import invalidation
from ..strategy.engine import construct
from ..strategy.signals import check_frames

MODE = "历史重建"


class Clock:
    def __init__(self, snapshot, start, config=DEFAULT):
        self.data = snapshot
        self.config = config
        self.at = start
        self.series = {k: Series(k, config) for k in STEPS}
        self.windows: dict = {k: [] for k in STEPS}
        self.next = {}
        self.results: dict = {}
        self.chain = {k: config.version for k in STEPS}
        for k, size in STEPS.items():
            end = boundary(k, start)
            count = 0
            while count < config.window and end - (count + 1) * size in snapshot.rows[k]:
                count += 1
            if count < 200:
                raise Invalid(k + " warmup")
            self.next[k] = end - count * size

    def advance(self, at):
        if at < self.at or at % 60000:
            raise Invalid("clock")
        self.at = at
        for k, step in STEPS.items():
            end = boundary(k, at)
            series = self.series[k]
            rows = self.windows[k]
            while self.next[k] < end:
                row = self.data.bar(k, self.next[k])
                if row["available"] > at or row["end"] != self.next[k] + step:
                    raise Invalid("future")
                rows.append(row)
                series.append(row)
                self.chain[k] = fingerprint([self.chain[k], row])
                self.next[k] += step
                # Recursive seeds are causal. Keep all rolling lookbacks, not the full tape.
                if len(rows) > self.config.window:
                    rows.pop(0)
                    series.points.pop(0)
                if len(series.data["close"]) >= 2 * self.config.window:
                    for v in series.data.values():
                        del v[: -self.config.window]

    def analysis(self):
        p = self.config
        base = dict(
            exchange="BingX",
            symbol=SYMBOL,
            as_of=self.at,
            algorithm_version=VERSION,
            config_version=p.version,
            mode=MODE,
            freshness="历史",
            preview=False,
            data_source="BingX REST",
        )
        frames = {}
        for k, step in STEPS.items():
            rows = self.windows[k]
            anchors = {
                label: self.windows[key][-1]
                for key, label in (("1d", "前日"), ("1w", "前周"))
                if STEPS[key] >= step
            }
            key = fingerprint([self.chain[k], anchors])
            if k not in self.results or self.results[k]["input_hash"] != key:
                pts = self.series[k].points
                result = evaluate(k, rows, pts, p, anchors, include_zones=k == "15m")
                # Detach short confirmation history so later appends cannot mutate old frames.
                self.results[k] = dict(
                    **result,
                    timeframe=k,
                    latest_confirmed_candle_time=rows[-1]["end"],
                    available_at=rows[-1]["end"],
                    input_hash=key,
                    data_version=key,
                    data_quality="已确认连续",
                    series=pts[-500:],
                    candles=[
                        dict(
                            time=r["time"],
                            **{f: float(r[f]) for f in ("open", "high", "low", "close", "volume")},
                        )
                        for r in rows[-500:]
                    ],
                )
            frames[k] = dict(**base, **self.results[k])
        return dict(**base, frames=frames, **combine(frames, p))


def gate(a, p, config=DEFAULT):
    return check_frames(a, a["as_of"], p, MODE, "历史", config.version)


def select(a, signals, profile, p, price, threshold=0, config=DEFAULT):
    at = a["as_of"]
    reason = gate(a, p, config)
    if reason:
        return None, reason
    choices = [s for s in signals if s["confirmed"] and s["name"] in profile.enabled]
    if len({s["side"] for s in choices}) > 1:
        return None, "多空候选冲突"
    plans = []
    reason = "未确认"
    quote = dict(time=at, source="BingX REST · 历史收盘参考")
    if price != D(str(a["frames"]["1m"]["indicators"]["close"])):
        raise Invalid("reference")
    for signal in choices:
        try:
            plan = construct(a, signal, quote, specification(at), at, profile, p, {}, price)
            if invalidation(plan, a["frames"], p) or plan["score"]["total"] < threshold:
                reason = "失效或评分过滤"
            else:
                plans.append(plan)
        except ValueError as e:
            reason = str(e)
    return (max(plans, key=lambda x: x["score"]["total"]), "") if plans else (None, reason)
