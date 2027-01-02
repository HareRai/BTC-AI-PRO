"""Research-only cross-period confirmation, never a candle source or admission.

Independent REST pairs remain the authority. This check compares every fully
covered higher candle with the exact ordered lower candles; aggregation is
only a consistency witness, never returned as strategy data or used to fix a
mismatch. Require latest complete overlap on every adjacent period.
"""
import json
from decimal import Decimal
from fractions import Fraction

from app.archive import boundary
from app.market import Invalid, STEPS, SYMBOL

FIELDS = ("open", "high", "low", "close", "volume")
ADJACENT = tuple(zip(STEPS, list(STEPS)[1:]))


def verified_rows(period, records, at):
    if period not in STEPS or type(at) is not int or not 200 <= len(records) <= 500:
        raise Invalid("cross-period window")
    out = {}
    end = boundary(period, at)
    prior = end - len(records) * STEPS[period]
    for rec in records:
        if len(rec) != 3 or rec[0] != "confirmed":
            raise Invalid("cross-period unconfirmed record")
        b = json.loads(rec[1])
        t = b["time"]
        if (type(t) is not int or t != prior or boundary(period,t) != t
                or b.get("symbol") != SYMBOL or b.get("interval") != period
                or b.get("closed") is not True or b.get("source") != "BingX REST"
                or b.get("quality") != "confirmed" or b.get("end") != t+STEPS[period]
                or type(b.get("requested")) is not int or type(b.get("updated")) is not int
                or type(rec[2]) is not int or rec[2] != b["updated"]
                or not b["end"] <= b["requested"] <= b["updated"] <= at):
            raise Invalid("cross-period identity/clock/gap")
        values = {}
        for k in FIELDS:
            s = b[k]
            if not isinstance(s,str) or len(s)>128:
                raise Invalid("cross-period decimal bound")
            v = Decimal(s)
            if not v.is_finite() or v < 0 or (k!="volume" and v==0):
                raise Invalid("cross-period decimal")
            values[k] = v
        if not values["low"] <= min(values["open"],values["close"]) <= max(values["open"],values["close"]) <= values["high"]:
            raise Invalid("cross-period OHLC")
        out[t] = values
        prior += STEPS[period]
    if prior != end:
        raise Invalid("cross-period latest window")
    return out


def compare(lower, higher, a, b):
    if lower not in STEPS or higher not in STEPS:
        raise Invalid("cross-period identity")
    base, wide = STEPS[lower], STEPS[higher]
    if wide<=base or wide%base or wide//base>60:
        raise Invalid("cross-period exact nesting")
    # Full eight-window verification still uses only ADJACENT. A direct
    # 1m aggregate for 15m/30m/1h is additionally allowed in diagnostics.
    conflicts, examined = [], []
    for t, target in b.items():
        pieces = [a.get(i) for i in range(t, t+wide, base)]
        if any(r is None for r in pieces):
            continue
        checked = dict(open=pieces[0]["open"], close=pieces[-1]["close"],
                       high=max(r["high"] for r in pieces), low=min(r["low"] for r in pieces),
                       volume=sum((Fraction(r["volume"]) for r in pieces), Fraction(0)))
        fields = [key for key in FIELDS if checked[key] != target[key]]
        examined.append(t)
        if fields:
            conflicts.append(dict(open=t, fields=fields))
    if not examined or examined[-1] != max(b):
        raise Invalid("cross-period latest overlap absent")
    return dict(lower=lower,higher=higher,examined=len(examined),matched=len(examined)-len(conflicts),
                latest_open=examined[-1],conflicts=conflicts)


def nested_report(records, at):
    if set(records) != set(STEPS):
        raise Invalid("cross-period eight windows required")
    raw = {p:verified_rows(p,records[p],at) for p in STEPS}
    return [compare(a,b,raw[a],raw[b]) for a,b in ADJACENT]


def require_nested(records, at):
    report = nested_report(records,at)
    if any(r["conflicts"] for r in report):
        raise Invalid("cross-period closed OHLCV conflict")
    return report
