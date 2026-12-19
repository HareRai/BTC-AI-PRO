"""Check inclusive UTC candle coverage without interpolating missing bars."""

from .candle_archive import Candle
from .market import STEPS, Invalid


def missing_ranges(
    candles: list[Candle], interval: str, start: int, end: int
) -> list[tuple[int, int]]:
    """Return inclusive missing open-time ranges, including both edges."""
    if interval not in STEPS:
        raise Invalid("interval")
    step = STEPS[interval]
    offset = 4 * 86400000 if interval == "1w" else 0
    if (
        type(start) is not int
        or type(end) is not int
        or start > end
        or (start - offset) % step
        or (end - offset) % step
    ):
        raise Invalid("coverage bounds")
    keys: set[int] = set()
    for candle in candles:
        if candle.interval != interval or (candle.time - offset) % step:
            raise Invalid("candle identity")
        if start <= candle.time <= end:
            keys.add(candle.time)
    missing: list[tuple[int, int]] = []
    cursor = start
    for key in sorted(keys):
        if key > cursor:
            missing.append((cursor, key - step))
        cursor = key + step
    if cursor <= end:
        missing.append((cursor, end))
    return missing
