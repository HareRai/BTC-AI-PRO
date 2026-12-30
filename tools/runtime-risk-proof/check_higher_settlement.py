"""Synthetic fixed offsets and independent cross-period witness checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from app.archive import boundary
from app.market import Invalid, STEPS
from phase8_higher_settlement import PLAN, fixed_schedule, replay

START=1798609500000  # synthetic natural 15m boundary

def fixture(root, fault=None):
    p=root/"raw.jsonl";last=START-1;seq=0
    with p.open("w") as out:
        for period in PLAN:
            target=boundary(period,last)+STEPS[period]
            for name,probe,a,b in fixed_schedule(period):
                for offset in (a,b):
                    seq+=1;w=target+offset
                    items=[]
                    for i in range(499,0,-1):
                        t=target-i*STEPS[name]
                        volume=10*STEPS[name]//60000
                        items.append(dict(time=t,open="50000",close="50000",high="50001",low="49999",volume=str(volume)))
                    if name==period and probe=="early" and offset==a:
                        items[-1]["volume"]="1"
                    if fault=="same wrong late" and name==period and probe in ("middle","late"):
                        items[-1]["volume"]="2"
                    if fault=="bad time" and seq==4:w+=10000
                    body=json.dumps(dict(code=0,data=items))
                    e=w-START+10000;last=w+100
                    out.write(json.dumps(dict(sequence=seq,period=name,end=target,requested=w,
                       requestedElapsed=e,received=w+100,receivedElapsed=e+100,body=body,
                       body_sha256="bad" if fault=="bad digest" and seq==1 else sha256(body.encode()).hexdigest()))+"\n")
    return p

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    r=replay(fixture(root))
    assert r["all_later_stable"] and not r["live_ready"] and not r["publish"]
    assert all(not w["pairs"][w["period"]+"_early"]["valid"] for w in r["windows"])
    assert all(w["cross_period"]["early_first_page_diagnostic"]["conflicts"] for w in r["windows"])
    r=replay(fixture(root,"same wrong late"))
    assert all(w["later_pairs_agree"] and not w["observed_later_stable"] for w in r["windows"])
    for fault in ("bad time","bad digest"):
        try:
            replay(fixture(root,fault))
            raise AssertionError(fault)
        except Invalid:
            pass
print("Higher-period synthetic: early mismatch, equal but wrong later pairs, boundary schedule and raw digest safeguards passed; no admission.")
