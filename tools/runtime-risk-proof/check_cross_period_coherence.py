"""Synthetic nested consistency and negative tests; no live admission."""
from copy import deepcopy
import json
from app.archive import boundary
from app.market import Invalid, STEPS
from cross_period_coherence import ADJACENT, require_nested

AT=1798608600000+45000

def seed():
    out={}
    for period,step in STEPS.items():
        end=boundary(period,AT)
        rows=[]
        for i in range(200,0,-1):
            t=end-i*step
            r=dict(time=t,end=t+step,symbol="BTC-USDT",interval=period,
                   source="BingX REST",quality="confirmed",closed=True,
                   requested=AT-100,updated=AT,
                   open="50000",close="50000",high="50001",low="49999",
                   volume=str(step//60000))
            rows.append(("confirmed",json.dumps(r),AT))
        out[period]=rows
    return out

def change(rows,p,fn):
    r=json.loads(rows[p][-1][1])
    fn(r)
    rows[p][-1]=("confirmed",json.dumps(r),AT)

def reject(rows,label):
    try:
        require_nested(rows,AT)
        raise AssertionError(label)
    except Invalid:
        print("PASS rejected "+label)

rows=seed();r=require_nested(rows,AT)
assert len(r)==7 and all(x["examined"]>0 and x["examined"]==x["matched"] for x in r)
print("PASS all seven adjacent exact OHLCV relationships")
for p in STEPS:
    rows=seed()
    change(rows,p,lambda r:r.update(volume=str(int(r["volume"])+1)))
    reject(rows,p+" volume mismatch")
for field,value in (("close","50000.1"),("high","50002"),("low","49998"),("open","50000.1")):
    rows=seed();change(rows,"5m",lambda r:r.update({field:value}));reject(rows,field+" mismatch")
for field,value in (("closed",False),("source","BingX WS"),("requested",AT+1),("updated",AT+1),
                    ("time",AT),("symbol","ETH-USDT")):
    rows=seed();change(rows,"5m",lambda r:r.update({field:value}));reject(rows,field+" invalid")
rows=seed();rows["5m"].pop();reject(rows,"gap/short history")
rows=seed();rows.pop("1w");reject(rows,"missing period")
print("Nested consistency research only; no strategy publication.")
