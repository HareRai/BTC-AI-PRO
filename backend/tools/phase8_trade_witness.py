"""Diagnostic only: can public trade records corroborate exact closed 1m OHLCV?

Never runs a strategy, imports a collector, writes a DB, or authorizes live data.
Receipt time does not establish authoritative exchange update order. A matching
closed window is retrospective evidence only; it proves nothing about interim
stream completeness or the next candle.
"""

import gzip
import io
import json
import sys
import time
from decimal import Decimal, localcontext

import httpx
from websockets.sync.client import connect

from app.market import STEPS, SYMBOL, Market, bars, number, timestamp
from app.stream import TOPIC, URL, decode

STEP = 60000
FIELDS = ("open", "high", "low", "close", "volume")
TOPICS = (TOPIC, *(f"{SYMBOL}@kline_{i}" for i in STEPS))


def now():
    return time.time_ns() // 1_000_000


def log(event, **fields):
    print(json.dumps(dict(event=event, utcMs=now(), **fields), separators=(",", ":")), flush=True)


def bounded_number(value, *, zero=False):
    if len(str(value)) > 80:
        raise ValueError("numeric evidence bound exceeded")
    return number(value, zero=zero)


def normalized(row):
    return {k: str(bounded_number(row[k], zero=k == "volume")) for k in FIELDS}


def summarize(trades):
    """Aggregate by exchange trade timestamp, never invent equal-time ordering."""
    if not trades:
        return {}
    first = min(t[0] for t in trades)
    last = max(t[0] for t in trades)
    first_prices = {t[1] for t in trades if t[0] == first}
    last_prices = {t[1] for t in trades if t[0] == last}
    # All input lengths, exponents and cardinality are bounded. Avoid
    # default Decimal precision silently rounding cumulative quantity.
    with localcontext() as ctx:
        ctx.prec = 160
        volume = sum((t[2] for t in trades), Decimal(0))
    return dict(
        open=str(next(iter(first_prices))) if len(first_prices) == 1 else None,
        high=str(max(t[1] for t in trades)),
        low=str(min(t[1] for t in trades)),
        close=str(next(iter(last_prices))) if len(last_prices) == 1 else None,
        volume=str(volume),
    )


def match_fields(a, b):
    return {
        k: a.get(k) is not None and Decimal(a[k]) == Decimal(b[k])
        for k in FIELDS
    }


def remember(trades, tid, record):
    if tid in trades:
        if trades[tid] != record:
            raise ValueError("conflicting trade ID")
        return False
    if len(trades) >= 200000:
        raise ValueError("trade evidence bound exceeded")
    trades[tid] = record
    return True


def read_closed(market, opening):
    timing = {}
    rows = market.get(
        "klines", interval="1m", startTime=opening, endTime=opening + STEP - 1,
        limit=1, _timing=timing,
    )
    parsed = bars(rows, "1m", timing["received"])
    if (
        timing["requested"] < opening + STEP
        or len(rows) != 1
        or len(parsed) != 1
        or parsed[0]["time"] != opening
        or not parsed[0]["closed"]
    ):
        raise ValueError("invalid exact closed response")
    return normalized(parsed[0]), timing


def run():
    # Two fully bracketed minutes, fixed bounded diagnostic. No reconnect.
    # UTC receipt boundaries are not exchange-clock calibration.
    first = ((now() + 15000) // STEP + 1) * STEP
    openings = (first, first + STEP)
    end = first + 2 * STEP + 10000
    deadline = time.monotonic() + (end - now()) / 1000
    trades = {}
    previous = {}
    counts = dict(trades=0, duplicates=0, heartbeat=0, rollback=0, klines=0)
    acks = set()
    log("start", openings=openings, mode="diagnostic_only_no_strategy", topics=TOPICS)
    with connect(URL, open_timeout=12, close_timeout=2) as ws:
        for topic in TOPICS:
            ws.send(json.dumps(dict(id=topic, reqType="sub", dataType=topic)))
        while time.monotonic() < deadline:
            try:
                raw = ws.recv(timeout=min(20, max(0.1, deadline - time.monotonic())))
            except TimeoutError:
                if time.monotonic() >= deadline:
                    break
                raise
            receipt = now()
            if isinstance(raw, bytes):
                if raw.startswith(b"\x1f\x8b"):
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577)
                if len(raw) > 1048576:
                    raise ValueError("oversize frame")
                raw = raw.decode()
            if raw == "Ping":
                ws.send("Pong")
                counts["heartbeat"] += 1
                continue
            msg = json.loads(raw)
            if type(msg.get("code")) is not int or msg["code"] != 0:
                raise ValueError("response")
            if msg.get("id") is not None and not msg.get("data"):
                topic = msg["id"]
                if topic not in TOPICS or topic in acks:
                    raise ValueError("invalid ack")
                acks.add(topic)
                if len(acks) == len(TOPICS) and receipt >= first:
                    raise ValueError("late acknowledgement")
                continue
            topic = msg.get("dataType")
            if topic not in acks:
                raise ValueError("unacknowledged topic")
            if topic == TOPIC:
                decode(raw)
                for t in msg["data"]:
                    if not isinstance(t["t"], str) or not t["t"].isdigit() or len(t["t"]) > 80:
                        raise ValueError("invalid trade ID")
                    stamp = timestamp(t["T"], receipt, 30000)
                    if stamp // STEP * STEP in openings:
                        record = (stamp, bounded_number(t["p"]), bounded_number(t["q"]))
                        inserted = remember(trades, t["t"], record)
                        counts["trades" if inserted else "duplicates"] += 1
                continue
            if topic != f"{SYMBOL}@kline_1m":
                continue
            if msg.get("s") != SYMBOL or not isinstance(msg.get("data"), list) or not msg["data"]:
                raise ValueError("invalid kline identity")
            for k in msg["data"]:
                opening = timestamp(k["T"], receipt)
                if opening % STEP or opening > receipt:
                    raise ValueError("invalid kline boundary")
                if not opening <= receipt < opening + STEP:
                    continue
                values = normalized(dict(zip(FIELDS, (k[f] for f in "ohlcv"), strict=True)))
                if not (
                    Decimal(values["low"]) <= min(Decimal(values["open"]), Decimal(values["close"]))
                    <= max(Decimal(values["open"]), Decimal(values["close"]))
                    <= Decimal(values["high"])
                ):
                    raise ValueError("invalid OHLC")
                counts["klines"] += 1
                old = previous.get(opening)
                # The reported presence of optional fields is not ordering proof.
                frame = dict(
                    received=receipt,
                    values=values,
                    envelope_time_keys=[f for f in ("E", "T", "ts", "timestamp") if f in msg],
                    row_time_keys=[f for f in ("E", "T", "ts", "timestamp") if f in k],
                )
                if old and Decimal(values["volume"]) < Decimal(old["values"]["volume"]):
                    counts["rollback"] += 1
                    if counts["rollback"] <= 8:
                        log("same_socket_volume_rollback", opening=opening, prior=old, current=frame)
                previous[opening] = frame
        if len(acks) != len(TOPICS) or not counts["heartbeat"] or now() < end:
            raise ValueError("incomplete diagnostic window")
    with httpx.Client(timeout=8) as client:
        market = Market(client)
        for opening in openings:
            group = [row for row in trades.values() if opening <= row[0] < opening + STEP]
            calculated = summarize(group)
            a, ta = read_closed(market, opening)
            b, tb = read_closed(market, opening)
            if tb["requested"] < ta["received"]:
                raise ValueError("nonsequential REST reads")
            dual = match_fields(a, b)
            agreement = match_fields(calculated, b)
            log(
                "closed_comparison", opening=opening, trade_count=len(group),
                trade_aggregate=calculated, rest_a=a, rest_b=b,
                rest_a_timing=ta, rest_b_timing=tb, rest_agrees=dual,
                trade_agrees=agreement, retrospective_match=all(dual.values()) and all(agreement.values()),
                last_active_kline=previous.get(opening),
            )
    log("diagnostic_complete", counts=counts, admission=False, strategy_publication=False)


def selftest():
    a = (120000, Decimal("10"), Decimal("0.1"))
    b = (120001, Decimal("12"), Decimal("0.02"))
    c = (120001, Decimal("11"), Decimal("0.03"))
    rows = {}
    assert remember(rows, "999999999999999999999", a)
    assert not remember(rows, "999999999999999999999", a)
    assert remember(rows, "2", b)
    assert remember(rows, "3", c)
    assert summarize(rows.values()) == dict(open="10", high="12", low="10", close=None, volume="0.15")
    closed = dict(open="10", high="12", low="10", close="11", volume="0.150")
    assert match_fields(summarize(rows.values()), closed) == dict(
        open=True, high=True, low=True, close=False, volume=True
    )
    assert not any(match_fields({}, closed).values())
    try:
        remember(rows, "2", c)
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting ID accepted")
    print("PASS: synthetic helper checks; not live evidence")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        selftest()
    elif not sys.argv[1:]:
        try:
            run()
        except Exception as exc:
            log("diagnostic_failed", error=type(exc).__name__, admission=False)
            raise
    else:
        raise SystemExit("unexpected arguments")
