"""Synthetic schedule and raw REST replay tests; no real data or admission."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.market import Invalid, STEPS
from phase8_closed_settlement import SCHEDULE, replay

BASE=1766649600000

def fixture(directory, bad=None):
    p=directory/"pages.jsonl"
    with p.open("w") as out:
        seq=0
        for n in range(2):
            end=BASE+n*300000
            for period,name,a,b in SCHEDULE:
                for offset in (a,b):
                    seq+=1
                    rows=[]
                    for i in range(200,0,-1):
                        rows.append(dict(time=end-i*STEPS[period],open="50000",
                                high="50010",low="49990",close="50001",volume="10"))
                    # An initial disagreement is never classified as a valid
                    # pair despite later independently stable observations.
                    if period=="5m" and name=="early" and n==0 and offset==a:
                        rows[-1]["volume"]="9"
                    if bad=="late divergence" and period=="5m" and name=="late":
                        rows[-1]["volume"]="11"
                    body=json.dumps(dict(code=0,data=rows))
                    w=end+offset;e=w-BASE+100000
                    if bad=="wrong timing" and seq==4:
                        w+=10000;e+=10000
                    out.write(json.dumps(dict(sequence=seq,period=period,end=end,
                        requested=w,requestedElapsed=e,received=w+100,receivedElapsed=e+100,
                        body=body,body_sha256="bad" if bad=="digest" and seq==1 else sha256(body.encode()).hexdigest()))+"\n")
    return p

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    r=replay(fixture(root),2)
    assert r["any_early_5m_rejection"] and r["all_later_5m_pairs_agree"]
    assert not r["windows"][0]["pairs"]["5m_early"]["valid"] and not r["live_ready"] and not r["publish"]
    assert not replay(fixture(root,"late divergence"),2)["all_later_5m_pairs_agree"]
    for fault in ("wrong timing","digest"):
        try:
            replay(fixture(root,fault),2)
            raise AssertionError("failed to reject "+fault)
        except Invalid:
            pass
print("5m closed settlement: synthetic fixed schedule, early rejection, late divergence, timing and digest checks passed; no live admission.")
