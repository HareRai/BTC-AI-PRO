"""Additional timing guard for rolling 5m closed pairs (no admission shortcut).

Three actual BingX close boundaries had inconsistent +9/+12.5s pairs and
identical independent +22/+25.5s and +36/+39.5s pairs. This is a conservative
minimum start time, not a promise of exchange finality. All original exact
pair, freshness, overlap, pacing, and timeout checks still apply.
"""
from app.archive import boundary

FIVE_MINUTE_SETTLE_MS = 22000


def settlement_wait(period, now):
    if period != "5m":
        return 0
    if type(now) is not int:
        raise ValueError("settlement clock")
    return max(0, boundary(period, now) + FIVE_MINUTE_SETTLE_MS - now)


def verify_pair_settlement(period, pair):
    if period != "5m":
        return
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError("settlement pair shape")
    first = pair[0]
    requested, end = first["requested"], first["end"]
    if (type(requested) is not int or type(end) is not int
            or boundary(period, requested) != end
            or settlement_wait(period, requested) != 0):
        raise ValueError("5m pair before observed settlement floor")
