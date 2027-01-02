"""Strict quote/close-boundary fixture checks; not live evidence."""
from unittest.mock import patch
from app.market import Invalid, STEPS
from phase8_authority_soak import current_quote, rolling_order, DURATION, MIN_OBSERVATIONS
from closed_authority_online import QuoteWitness

assert DURATION==7200000 and MIN_OBSERVATIONS==121
assert rolling_order(list(reversed(tuple(STEPS))))==["1m","1w","1d","4h","1h","30m","15m","5m"]
assert rolling_order(["5m","1m"])==["1m","5m"]
assert rolling_order(["1m"])==["1m"]
assert rolling_order([])==[]
q=QuoteWitness()
base=1798585920000
elapsed=200000
q.ack=True
q.last_ping=elapsed-50
q.accept_trade(dict(s="BTC-USDT",T=base,t="123456789012345678901",p="42000",q="0.01"),base+10)


def reject():
    try:
        current_quote(q)
    except Invalid:
        return
    raise AssertionError("unsafe quote accepted")


with patch("phase8_authority_soak.wall",return_value=base+100), patch("phase8_authority_soak.mono",return_value=elapsed):
    a=current_quote(q)
    assert a["age_ms"]==100 and a["receipt_age_ms"]==90 and a["heartbeat_age_ms"]==50
    q.ambiguous=True
    reject()
    q.ambiguous=False
    q.error="synthetic transport"
    reject()
    q.error=None
    q.last_ping=elapsed-25001
    reject()
    q.last_ping=elapsed-50
    q.receipt=base+101
    reject()
    q.receipt=base+10
with patch("phase8_authority_soak.wall",return_value=base-1),patch("phase8_authority_soak.mono",return_value=elapsed):
    reject()
with patch("phase8_authority_soak.wall",return_value=base+10001),patch("phase8_authority_soak.mono",return_value=elapsed):
    reject()
print("ALTERNATIVE_SOAK_SYNTHETIC_PASS: simultaneous closes, exact duration, no future/stale/ambiguous quote")
