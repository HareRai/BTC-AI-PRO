"""Additional timing floor for measured rolling closed pairs; no shortcut.

Actual 5m (three), 15m, 30m and 1h (one each) natural close boundaries had
inconsistent +9/+12.5s pairs and agreeing independent +22/+25.5s and
+36/+39.5s pairs. This minimum is not exchange finality. All original
exact pair, freshness, overlap, pacing and timeout checks still apply.
"""
from app.archive import boundary

MEASURED_SETTLEMENT_PERIODS = ("5m", "15m", "30m", "1h")
MEASURED_SETTLE_MS = 22000


def settlement_wait(period, now):
    if period not in MEASURED_SETTLEMENT_PERIODS:
        return 0
    if type(now) is not int:
        raise ValueError("settlement clock")
    return max(0, boundary(period, now) + MEASURED_SETTLE_MS - now)


def verify_pair_settlement(period, pair):
    if period not in MEASURED_SETTLEMENT_PERIODS:
        return
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError("settlement pair shape")
    first = pair[0]
    requested, end = first["requested"], first["end"]
    if (type(requested) is not int or type(end) is not int
            or boundary(period, requested) != end
            or settlement_wait(period, requested) != 0):
        raise ValueError(period + " pair before observed settlement floor")
