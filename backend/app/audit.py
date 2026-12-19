"""Manual public-market checks. Emit JSONL without account or network credentials."""

import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx

from .market import PATHS, STEPS, SYMBOL, Invalid, Market, bars, number, quote, timestamp


def log(**kwargs):
    print(
        json.dumps(dict(utc=datetime.now(UTC).isoformat(), **kwargs), separators=(",", ":")),
        flush=True,
    )


def observe(name, params, status, code, ms):
    log(name=name, params=params, status=status, code=code, ms=ms)


def now():
    return time.time_ns() // 1_000_000


def page(m: Market, i: str, count: int, **params: Any):
    data = m.get("klines", interval=i, limit=count, **params)
    rows = bars(data, i, now())
    if any(
        not params.get("startTime", 0) <= r["time"] <= params.get("endTime", now()) for r in rows
    ):
        raise Invalid("outside range")
    return rows


def sample(m: Market, i: str):
    step = STEPS[i]
    rows = page(m, i, 210 if i == "1w" else 8)
    pivot = rows[0]["time"]
    prev = page(m, i, 6, startTime=pivot - 5 * step, endTime=pivot + step - 1)
    if prev[-1] != rows[0] or len(prev) < 2:
        raise Invalid("page overlap")
    series = bars(prev + rows, i, now())
    log(
        interval=i,
        latest=series[-1]["time"],
        oldest=series[0]["time"],
        size=len(series),
        closed=sum(r["closed"] for r in series),
        overlap=True,
    )
    return series[-1]["time"]


def history(m: Market, i: str, anchor: int):
    # Search discrete two-bar windows, not proof of full continuous history.
    step = STEPS[i]
    lo = 0
    earliest = anchor
    hi = (anchor - 1514764800000) // step
    while hi - lo > 1:
        mid = (lo + hi) // 2
        start = anchor - mid * step
        try:
            rows = page(m, i, 2, startTime=start, endTime=start + 2 * step - 1)
        except Invalid as exc:
            if str(exc) != "empty":
                raise
            hi = mid
        else:
            earliest = rows[0]["time"]
            lo = mid
            if rows[0]["time"] != start:
                break
    log(
        history=i,
        earliest_sample=earliest,
        older_empty_or_floor=anchor - hi * step,
    )


def check_fields(name, data):
    row = data[0] if isinstance(data, list) else data
    if not isinstance(row, dict) or row.get("symbol", SYMBOL) != SYMBOL:
        raise Invalid("symbol")
    if name not in {"trades", "depth"} and row.get("symbol") != SYMBOL:
        raise Invalid("missing symbol")
    if name == "price":
        quote(row, now())
    elif name == "contracts":
        if row["asset"] != "BTC" or row["currency"] != "USDT" or row["status"] != 1:
            raise Invalid("inactive contract")
        for k in ("quantityPrecision", "pricePrecision", "tradeMinQuantity", "tradeMinUSDT"):
            number(row[k], zero=True)
    elif name == "ticker":
        if not number(row["lowPrice"]) <= number(row["lastPrice"]) <= number(row["highPrice"]):
            raise Invalid("daily range")
        for k in ("volume", "quoteVolume"):
            number(row[k], zero=True)
        if not Decimal(row["priceChangePercent"]).is_finite():
            raise Invalid("change")
    elif name == "depth":
        for side in ("bids", "asks"):
            prices = [number(level[0]) for level in row[side]]
            for level in row[side]:
                number(level[1])
            if not prices or prices != sorted(prices, reverse=side == "bids"):
                raise Invalid("depth")
        if number(row["bids"][0][0]) >= number(row["asks"][0][0]):
            raise Invalid("crossed")
        timestamp(row["T"], now(), 60000)
    elif name == "openInterest":
        number(row["openInterest"], zero=True)
        timestamp(row["time"], now(), 300000)
    elif name == "trades":
        for trade in data:
            number(trade["price"])
            number(trade["qty"])
            timestamp(trade["time"], now())
    elif name == "premiumIndex":
        number(row["markPrice"])
        number(row["indexPrice"])
        if not Decimal(row["lastFundingRate"]).is_finite() or row["nextFundingTime"] <= now():
            raise Invalid("premium")
    elif name == "fundingRate":
        for entry in data:
            if entry["symbol"] != SYMBOL or not Decimal(entry["fundingRate"]).is_finite():
                raise Invalid("funding")
            timestamp(entry["fundingTime"], now())
    return row


def main():
    failed = []
    with httpx.Client(timeout=12) as client:
        m = Market(client, observe)
        for name in sorted(PATHS.keys() - {"klines"}):
            try:
                data = m.get(
                    name, **({"limit": 5} if name in ("trades", "fundingRate", "depth") else {})
                )
                row = check_fields(name, data)
                log(
                    endpoint=name,
                    fields=sorted(row),
                    sample=row
                    if name != "depth"
                    else dict(bid=row["bids"][0], ask=row["asks"][0], T=row.get("T")),
                )
            except (
                ValueError,
                ArithmeticError,
                KeyError,
                TypeError,
                AttributeError,
                IndexError,
            ) as exc:
                failed.append(name)
                log(failed=name, error=str(exc)[:60])
        anchors = {}
        for i in STEPS:
            try:
                anchors[i] = sample(m, i)
            except (ValueError, ArithmeticError, KeyError, TypeError, IndexError) as exc:
                failed.append(i)
                log(failed=i, error=str(exc)[:60])
        for i, a in anchors.items():
            try:
                history(m, i, a)
            except (ValueError, ArithmeticError, KeyError, TypeError, IndexError) as exc:
                failed.append("history:" + i)
                log(failed=i, error=str(exc)[:60])
    log(failures=failed)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
