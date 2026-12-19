"""Manual, online only. Check documented page sizes and closed-bar continuity."""

import httpx

from app.audit import log, observe, page
from app.market import STEPS, Invalid, Market


def main():
    failures = []
    with httpx.Client(timeout=20) as client:
        market = Market(client, observe)
        for interval in STEPS:
            limit = 1440 if interval == "1m" else 1000
            try:
                data = page(market, interval, limit)
                log(
                    interval=interval,
                    requested=limit,
                    count=len(data),
                    start=data[0]["time"],
                    end=data[-1]["time"],
                    closed=sum(row["closed"] for row in data),
                )
            except (Invalid, ValueError, TypeError, KeyError) as exc:
                failures.append(interval)
                log(interval=interval, failure=str(exc)[:60])
    if failures:
        raise SystemExit(",".join(failures))


if __name__ == "__main__":
    main()
