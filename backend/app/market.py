"""BTC-USDT only. Never accept a caller-provided host or exchange path."""

import random
import threading
import time
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

SYMBOL = "BTC-USDT"
BASE = "https://open-api.bingx.com/openApi/swap/"
PATHS = {
    name: f"v2/quote/{name}"
    for name in (
        "price",
        "contracts",
        "ticker",
        "premiumIndex",
        "fundingRate",
        "openInterest",
        "depth",
        "trades",
    )
}
PATHS["klines"] = "v3/quote/klines"
STEPS = dict(
    zip(
        "1m 5m 15m 30m 1h 4h 1d 1w".split(),
        (n * 60000 for n in (1, 5, 15, 30, 60, 240, 1440, 10080)),
        strict=True,
    )
)


class Invalid(ValueError):
    pass


def number(value: Any, *, zero=False) -> Decimal:
    try:
        n = Decimal(str(value))
    except InvalidOperation:
        raise Invalid("numeric") from None
    if not n.is_finite() or n < 0 or (not zero and n == 0) or abs(n.adjusted()) > 30:
        raise Invalid("range")
    return n


def timestamp(t: Any, now: int, age: int | None = None) -> int:
    if (
        type(t) is not int
        or t < 1_500_000_000_000
        or t > now + 5000
        or (age is not None and now - t > age)
    ):
        raise Invalid("timestamp")
    return t


def quote(data: Any, now: int) -> dict:
    if not isinstance(data, dict) or data.get("symbol") != SYMBOL:
        raise Invalid("symbol")
    return dict(
        symbol=SYMBOL,
        price=format(number(data.get("price")), "f"),
        time=timestamp(data.get("time"), now, 15000),
        received=now,
        source="BingX",
    )


def bars(rows: Any, interval: str, now: int) -> list[dict]:
    if not isinstance(rows, list) or not rows:
        raise Invalid("empty")
    step = STEPS[interval]
    offset = 4 * 86400000 if interval == "1w" else 0
    by_time: dict[int, dict] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise Invalid("shape")
        t = timestamp(row.get("time"), now)
        if (t - offset) % step or t > now:
            raise Invalid("boundary")
        o, h, low, c = [number(row.get(k)) for k in ("open", "high", "low", "close")]
        number(row.get("volume"), zero=True)
        if not low <= min(o, c) <= max(o, c) <= h:
            raise Invalid("OHLC")
        if t in by_time and by_time[t] != row:
            raise Invalid("conflicting duplicate")
        by_time[t] = row
    keys = sorted(by_time)
    if any(b - a != step for a, b in zip(keys, keys[1:])):
        raise Invalid("gap")
    return [dict(by_time[t], closed=t + step <= now) for t in keys]


class Market:
    """Single-process pacing. Only transient failures get bounded retries."""

    def __init__(self, client: httpx.Client, observe: Callable[..., None] | None = None):
        self.client = client
        self.observe = observe
        self.lock = threading.Lock()
        self.next_call = 0.0

    def get(self, name: str, **params: Any) -> Any:
        _timing: dict[str, int] | None = params.pop("_timing", None)
        path = PATHS[name]
        with self.lock:
            for attempt in range(3):
                if self.next_call - time.monotonic() > 30:
                    raise Invalid("cooldown")
                time.sleep(max(0, self.next_call - time.monotonic()))
                start = time.monotonic()
                status = code = None
                cooldown = 0
                try:
                    # Measure the actual attempt after lock, pacing and any retries.
                    if _timing is not None:
                        _timing["requested"] = time.time_ns() // 1_000_000
                    response = self.client.get(BASE + path, params={**params, "symbol": SYMBOL})
                    if _timing is not None:
                        _timing["received"] = time.time_ns() // 1_000_000
                    status = response.status_code
                    if status in (418, 429, 503):
                        raw = response.headers.get("Retry-After", "")
                        cooldown = int(raw) if raw.isdigit() and len(raw) < 9 else 0
                    if status == 200:
                        obj = response.json()
                        if not isinstance(obj, dict) or type(obj.get("code")) is not int:
                            raise Invalid("envelope")
                        code = obj["code"]
                        if code == 0:
                            if obj.get("data") == []:
                                raise Invalid("empty")
                            if not obj.get("data"):
                                raise Invalid("missing")
                            return obj["data"]
                        if code != 100410:
                            raise Invalid("business")
                    elif status not in (408, 429) and status < 500:
                        if status == 418:
                            cooldown = max(cooldown, 300)
                        raise Invalid("http")
                except httpx.TransportError:
                    pass
                finally:
                    self.next_call = max(start + 2.5, time.monotonic() + cooldown)
                    if self.observe:
                        self.observe(
                            name, params, status, code, round((time.monotonic() - start) * 1000)
                        )
                self.next_call = max(
                    self.next_call, time.monotonic() + 2 ** (attempt + 1) + random.random()
                )
                if cooldown > 30:
                    break
            raise Invalid("temporarily unavailable")
