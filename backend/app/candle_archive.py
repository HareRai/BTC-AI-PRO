"""Pure reconciliation rules; persistence and live ingestion are separate."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .market import STEPS, SYMBOL, Invalid, number, timestamp


@dataclass(frozen=True)
class Candle:
    interval: str
    time: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    closed: bool
    received: int


def normalize(row: dict[str, Any], interval: str, received: int) -> Candle:
    if interval not in STEPS or row.get("symbol", SYMBOL) != SYMBOL:
        raise Invalid("candle identity")
    t = timestamp(row.get("time"), received)
    step = STEPS[interval]
    offset = 4 * 86400000 if interval == "1w" else 0
    if t > received or (t - offset) % step:
        raise Invalid("boundary")
    o, h, low, c = (number(row.get(k)) for k in ("open", "high", "low", "close"))
    v = number(row.get("volume"), zero=True)
    if not low <= min(o, c) <= max(o, c) <= h:
        raise Invalid("OHLC")
    # Time eligibility only, not proof of exchange finality.
    return Candle(interval, t, o, h, low, c, v, t + step <= received, received)


def reconcile(previous: Candle, incoming: Candle) -> Candle:
    """Reject conflicting closed rows; ignore older observations."""
    if (previous.interval, previous.time) != (incoming.interval, incoming.time):
        raise Invalid("candle identity")
    if previous.closed:
        old = (previous.open, previous.high, previous.low, previous.close, previous.volume)
        new = (incoming.open, incoming.high, incoming.low, incoming.close, incoming.volume)
        if incoming.closed and old != new:
            raise Invalid("closed candle conflict")
        return previous
    if incoming.received < previous.received:
        return previous
    if incoming.received == previous.received and incoming != previous:
        raise Invalid("ambiguous observation")
    return incoming


def gaps(candles: list[Candle], interval: str) -> list[tuple[int, int]]:
    """Return inclusive missing-open ranges between observed candles."""
    if interval not in STEPS or any(c.interval != interval for c in candles):
        raise Invalid("interval")
    step = STEPS[interval]
    keys = sorted({c.time for c in candles})
    return [(a + step, b - step) for a, b in zip(keys, keys[1:]) if b - a > step]
