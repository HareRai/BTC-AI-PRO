"""Synthetic tests only. Run with original pure analysis package or full backend."""
from copy import deepcopy
from app.archive import boundary
from app.market import STEPS
from closed_authority import ClosedAuthority

START=1798585920000
ELAPSED=1000
ORDER=list(reversed(tuple(STEPS)))


def pages(period, at, e):
    end=boundary(period,at)
    step=STEPS[period]
    data=[]
    count=300 if period=="1w" else 500
    for n in range(count):
        t=end-(count-n)*step
        price=40000+(t//step % 1000)
        data.append(dict(time=t,open=str(price),high=str(price+10),
                         low=str(price-10),close=str(price+1),volume="10"))
    return [dict(requested=at+j*3500,received=at+j*3500+100,
                 requestedElapsed=e+j*3500,receivedElapsed=e+j*3500+100,
                 end=end,rows=deepcopy(data)) for j in range(2)]


def seeded():
    o=ClosedAuthority(START,ELAPSED)
    for idx,i in enumerate(ORDER):
        at=START+idx*7000
        e=ELAPSED+idx*7000
        o.update(i,pages(i,at,e),at+3600,e+3600)
    return o


def rejected(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("invalid evidence accepted")


o=seeded()
at=START+52600
assert not o.missing(at)
assert set(o.records)==set(STEPS)
assert o.missing(START+60000)==["1m"]
fresh=pages("1m",START+62000,ELAPSED+62000)
o.update("1m",fresh,START+65600,ELAPSED+65600)
assert not o.missing(START+65600)
assert o.ends["1m"]==START+60000
summary=o.assess(START+65600,ELAPSED+65600)
assert summary["live_ready"] is False and summary["publish"] is False
assert summary["rows"]["1w"]==300 and len(summary["ends"])==8
a=seeded()
bad=deepcopy(fresh)
for p in bad:
    p["rows"][-2]["volume"]="11"
rejected(lambda:a.update("1m",bad,START+65600,ELAPSED+65600))
assert a.failed
rejected(lambda:a.assess(START+66000,ELAPSED+66000))
a=seeded()
bad=deepcopy(fresh)
bad[1]["rows"][-1]["volume"]="12"
rejected(lambda:a.update("1m",bad,START+65600,ELAPSED+65600))
assert a.failed
a=seeded()
bad=deepcopy(fresh)
bad[1]["requestedElapsed"]+=1000
rejected(lambda:a.update("1m",bad,START+65600,ELAPSED+65600))
a=seeded()
rejected(lambda:a.assess(START+60000,ELAPSED+60000))
a=ClosedAuthority(START,ELAPSED)
rejected(lambda:a.update("1m",fresh,START+65600,ELAPSED+65600))
a=seeded()
rejected(lambda:a.update("1m",fresh,START+96000,ELAPSED+96000+1000))
print("CLOSED_AUTHORITY_SYNTHETIC_PASS; actual live admission remains disabled")

# Separate witness: explicit exchange timestamp ordering only; no fabricated
# live K-line order. The test is synthetic and never opens a socket.
from closed_authority_online import QuoteWitness

q=QuoteWitness()
a=dict(s="BTC-USDT",t="123456789012345678901",T=START,p="42000",q="0.01")
q.accept_trade(a,START)
q.accept_trade(a,START+500)
assert q.count==1 and q.duplicates==1 and q.receipt==START
q.accept_trade(dict(a,t="2",T=START-1,p="41999"),START+500)
assert q.trade_time==START and q.older==1 and q.receipt==START
q.accept_trade(dict(a,t="3",p="42001"),START+500)
assert q.ambiguous
q.accept_trade(dict(a,t="4",T=START+1,p="42002"),START+500)
assert not q.ambiguous and q.trade_time==START+1
rejected(lambda:q.accept_trade(dict(a,p="1"),START+500))
print("TIMESTAMPED_TRADE_WITNESS_SYNTHETIC_PASS")
