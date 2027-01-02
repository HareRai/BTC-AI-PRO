"""Synthetic exact-duration quote sampling boundaries, not live acceptance."""
from app.market import Invalid
from phase8_period_isolation_online import StrictQuoteSamples,DURATION,MIN_OBSERVATIONS

assert DURATION==7200000 and MIN_OBSERVATIONS==121
valid=dict(quote_witness=True)
invalid=dict(quote_witness=False)

def deny(fn,*args):
    try:
        fn(*args)
    except Invalid:
        return
    raise AssertionError("unsafe long sample accepted")

q=StrictQuoteSamples()
q.add(100,valid)
deny(q.add,1100,invalid)
deny(q.add,1099,valid)
deny(q.add,2101,valid)
deny(q.complete,100+DURATION)
q=StrictQuoteSamples()
for n in range(7201):
    q.add(100+n*1000,valid)
assert q.complete(100+DURATION)==dict(samples=7201,first_elapsed=100,
    last_elapsed=7200100,max_gap_ms=1000,duration_ms=DURATION)
deny(q.complete,100+DURATION-1)
deny(q.complete,100+DURATION+2001)
q=StrictQuoteSamples()
for n in range(3601):
    q.add(100+n*2000,valid)
deny(q.complete,100+DURATION) # one sample per two seconds is insufficient
print("STRICT_LONG_ISOLATION_SYNTHETIC_PASS: exact duration, sample count, quote availability, cadence and gap")
