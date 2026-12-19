"""Read-only BingX USDT perpetual trade feed and bounded soak probe."""

import gzip
import json
import math
import sys
import time
import zlib
from datetime import UTC, datetime

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

URL = "wss://open-api-swap.bingx.com/swap-market"
TOPIC = "BTC-USDT@trade"


def decode(raw):
    if isinstance(raw, bytes):
        if raw.startswith(b"\x1f\x8b"):
            raw = gzip.decompress(raw)
        raw = raw.decode()
    if raw == "Ping":
        return "heartbeat"
    obj = json.loads(raw)
    if not isinstance(obj, dict) or type(obj.get("code")) is not int or obj["code"] != 0:
        raise ValueError("subscription error")
    if obj.get("id") == "phase1" and not obj.get("data"):
        return "ack"
    if obj.get("dataType") != TOPIC or not isinstance(obj.get("data"), list) or not obj["data"]:
        raise ValueError("unexpected topic or empty data")
    for tick in obj["data"]:
        if type(tick["T"]) is not int or isinstance(tick["p"], bool):
            raise ValueError("invalid trade type")
        if tick["s"] != "BTC-USDT" or not math.isfinite(float(tick["p"])) or float(tick["p"]) <= 0:
            raise ValueError("invalid trade")
        if not -5 <= time.time() - tick["T"] / 1000 <= 30:
            raise ValueError("trade timestamp")
    return "trade"


def run(seconds, drills=0, dial=connect):
    start = time.monotonic()
    counts = dict(ack=0, heartbeat=0, trade=0, errors=0, drills=0)
    failures = 0
    checkpoint = start

    def report(event):
        print(
            json.dumps(
                dict(
                    utc=datetime.now(UTC).isoformat(),
                    seconds=round(time.monotonic() - start, 2),
                    event=event,
                    **counts,
                )
            ),
            flush=True,
        )

    while time.monotonic() - start < seconds:
        try:
            with dial(URL, open_timeout=12, close_timeout=2) as ws:
                ws.send(json.dumps(dict(id="phase1", reqType="sub", dataType=TOPIC)))
                acknowledged = False
                while time.monotonic() - start < seconds:
                    kind = decode(ws.recv(timeout=20))
                    if kind == "heartbeat":
                        ws.send("Pong")
                    if kind == "ack":
                        if acknowledged:
                            raise ValueError("duplicate acknowledgement")
                        acknowledged = True
                        report("subscribed")
                    if kind == "trade":
                        if not acknowledged:
                            raise ValueError("missing ack")
                        failures = 0
                    counts[kind] += 1
                    if time.monotonic() - checkpoint >= 60:
                        report("minute")
                        checkpoint = time.monotonic()
                    if kind == "trade" and counts["drills"] < drills:
                        counts["drills"] += 1
                        report("controlled_close")
                        break
        except (
            OSError,
            zlib.error,
            WebSocketException,
            ValueError,
            KeyError,
            TypeError,
            EOFError,
        ) as exc:
            counts["errors"] += 1
            failures += 1
            report(type(exc).__name__)
        if time.monotonic() - start < seconds:
            time.sleep(min(30, 2 ** min(5, failures)))
    report("end")
    return counts


if __name__ == "__main__":
    drills = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    result = run(int(sys.argv[1]), drills)
    if (
        result["errors"]
        or not result["heartbeat"]
        or result["drills"] != drills
        or result["ack"] != drills + 1
        or result["trade"] <= drills
    ):
        sys.exit(1)
