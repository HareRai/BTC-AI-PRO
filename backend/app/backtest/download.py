"""Offline snapshot builder. Run serially outside the live collector."""

import gzip
import json
import sys
import time
from pathlib import Path

import httpx

from ..archive import boundary, now
from ..market import STEPS, SYMBOL, Invalid, Market, bars

DAY = 86400000
FIELDS = ("open", "high", "low", "close", "volume")


def fetch(m, k, left, end, size):
    clock: dict = {}
    if k == "funding":
        data = m.get("fundingRate", startTime=left, endTime=end - 1, limit=size, _timing=clock)
        if any(r["symbol"] != SYMBOL for r in data):
            raise Invalid("funding symbol")
        items = sorted([[x["fundingTime"], str(x["fundingRate"])] for x in data])
    else:
        data = m.get(
            "klines", interval=k, startTime=left, endTime=end - 1, limit=size, _timing=clock
        )
        items = [
            [r["time"], *(str(r[f]) for f in FIELDS)] for r in bars(data, k, clock["requested"])
        ]
    if not left <= items[0][0] <= items[-1][0] < end <= clock["requested"] <= clock["received"]:
        raise Invalid("outside closed range")
    return dict(k=k, left=left, end=end, rows=items, duplicates=len(data) - len(items), **clock)


def collect(m, stream, end, days):
    def emit(x):
        stream.write(json.dumps(x, separators=(",", ":")) + "\n")

    emit(dict(symbol=SYMBOL, exchange="BingX", market="swap", end=end, days=days, downloaded=now()))
    # Native higher-period warm-up before the earliest requested research day.
    for k in ("1w", "1d", "4h", "1h", "30m", "15m", "5m", "funding", "1m"):
        step = STEPS.get(k, 8 * 3600000)
        size = {"1m": 1440, "funding": 500}.get(k, 1000)
        right = boundary(k, end) if k in STEPS else end + 1
        start = end - days * DAY - 640 * step
        if k in ("5m", "15m"):
            start = right - size * step
        if k == "1m":
            start = end - (days + 28) * DAY
        if k == "funding":
            start = end - (days + 1) * DAY
        count = 0
        for _ in range(850):
            left = max(
                start - start % step if k != "1w" else boundary(k, start), right - size * step
            )
            try:
                for attempt in range(4):
                    try:
                        page = fetch(m, k, left, right, size)
                        break
                    except Invalid as exc:
                        if str(exc) not in {"temporarily unavailable", "cooldown"} or attempt == 3:
                            raise
                        print(k, "backoff", left, attempt, flush=True)
                        time.sleep(30 * (attempt + 1))
                if k == "1m" and count % 14400 == 0:
                    print(k, "cursor", left, flush=True)
                if k == "1m":
                    time.sleep(4.5)
                first = page["rows"][0][0]
                if count and first >= right - step and k != "funding":
                    raise Invalid("no progress")
                emit(page)
                count += len(page["rows"])
                if (
                    first <= left
                    and left <= start
                    or first > left + step
                    and len(page["rows"]) < size
                ):
                    break
                right = first + step if k != "funding" else first
            except (ValueError, TypeError, KeyError, httpx.HTTPError) as e:
                emit(dict(k=k, unavailable=[left, right], reason=str(e)[:80]))
                print(k, "unavailable", left, right, str(e)[:80], flush=True)
                break
        print(k, "raw", count, flush=True)
    emit(dict(complete=True, finished=now()))


if __name__ == "__main__":
    path = Path(sys.argv[1])
    days = int(sys.argv[2])
    if not 1 <= days <= 730:
        raise ValueError("1..730")
    end = now() // DAY * DAY
    with httpx.Client(timeout=25) as client, gzip.open(path, "xt", encoding="utf-8") as out:
        collect(Market(client), out, end, days)
