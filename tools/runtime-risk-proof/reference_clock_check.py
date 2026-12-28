"""Synthetic reproducible same-session reference-clock fixture. No online data."""
from copy import deepcopy
import json
import sys
import random
from app.archive import boundary
from app.market import STEPS
import live_core as core
from live_check import clock, fresh_pair, kline, trade
from live_replay_check import fixture
from live_replay import check_live_prefix, check_live_recording
from reference_clock import assess, anchor_for, assess_closed_only

BASE=1798446600000
M=100000
N=0
checks=0
def check(condition,label):
    global checks
    checks+=1
    if not condition:raise AssertionError(label)

def timing(packet,offset,rtt=60,full=True):
    w,m,n=packet["startWall"],packet["startElapsed"],packet["elapsed"]
    def group(post):
        d=n+5000 if post else m-21000
        return [dict(send=w+x-m,receive=w+x-m+rtt,monoSend=x,monoReceive=x+rtt,server=w+x-m+rtt//2+offset)
            for x in (d+i*4000 for i in range(5))]
    networks=[dict(wall=w-1000,elapsed=m-1000,network=w-1000+offset-95)]
    if full:networks.append(dict(wall=w+n-m+1000,elapsed=n+1000,network=w+n-m+1000+offset-95))
    return dict(pre=group(False),post=group(True) if full else [],network=networks,
                attempts=19 if full else 0,session=packet["session"])

def full_fixture(offset=950):
    packet,pairs=fixture()
    start=BASE+10000;end=BASE+80000; n=M+end-start
    packet.update(session=7,startWall=start-offset,startElapsed=M,wall=end-offset,elapsed=n,frames=[])
    def emit(when,raw):
        packet["frames"].append(dict(wall=when-offset,elapsed=M+when-start,raw=raw))
    for topic in core.TOPICS:emit(start+100,json.dumps(dict(code=0,id=topic)))
    for d in (1000,20000,40000,60000):emit(start+d,"Ping")
    clock[0]=BASE+60000
    emit(BASE+60393,kline("1m"))
    clock[0]=end
    for period in STEPS:
        pairs[period]=fresh_pair(period)
        emit(end-50,kline(period))
    emit(end-50,trade(end-150))
    packet["frames"].sort(key=lambda x:(x["elapsed"]))
    order=[]
    for period in ("1w","1d","4h","1h","30m","15m","5m","1m"):
        if period=="1m":
            order.extend(packet["riskInputs"][k] for k in ("contracts","premiumIndex","fundingRate"))
        order.extend(pairs[period])
    for i,row in enumerate(order):
        a=start+5000+3500*i;b=a+100
        row.update(requested=a-offset,received=b-offset,requestedElapsed=M+a-start,receivedElapsed=M+b-start)
    premium=packet["riskInputs"]["premiumIndex"]["raw"]["data"]
    premium.update(time=end-20000,nextFundingTime=end+3600000)
    for row in packet["riskInputs"]["fundingRate"]["raw"]["data"]:row["fundingTime"]=end-3600000
    return packet,pairs,timing(packet,offset)

def prefix_fixture(offset=950):
    event=BASE+60000;true_received=event+393;start=true_received-9000
    packet=dict(session=8,startWall=start-offset,startElapsed=M,wall=true_received-offset,elapsed=M+9000,frames=[],riskInputs={})
    for topic in core.TOPICS:
        packet["frames"].append(dict(wall=start-offset,elapsed=M,raw=json.dumps(dict(code=0,id=topic))))
    for i in range(33):
        d=100+i*100
        packet["frames"].append(dict(wall=start-offset+d,elapsed=M+d,raw="Ping"))
    clock[0]=event
    packet["frames"].append(dict(wall=true_received-offset,elapsed=M+9000,raw=kline("1m")))
    return packet,timing(packet,offset,full=False)

def closed_only_fixture():
    # Completely synthetic nonconstant candles, not a reconstruction of a
    # user's private phone capture. 238 timing-uncertain trade rows and no
    # definite future rows reproduce the class of real-world uncertainty.
    from math import sin
    p,pairs,proof=full_fixture()
    for period,ps in pairs.items():
        for j,row in enumerate(ps[0]["rows"]):
            o=100+j*.02+4*sin(j*.3);c=100+(j+1)*.02+4*sin((j+1)*.3)
            row.update(open=str(o),close=str(c),high=str(max(o,c)+1),low=str(min(o,c)-1),volume=str(10+j%9))
        ps[1]["rows"]=deepcopy(ps[0]["rows"])
    anchor=anchor_for(p,proof,full=True)
    last=p["frames"][-1]
    lo,hi=anchor.coordinates(last["wall"],last["elapsed"])
    data=[]
    for n in range(238):
        data.append(dict(s="BTC-USDT",p="100",q="1",t=str(10000+n),T=(lo+hi)//2))
    last["raw"]=json.dumps(dict(code=0,dataType=core.TOPIC,data=data))
    return p,pairs,proof


def check_closed_only():
    p,r,e=closed_only_fixture()
    raw=json.dumps([p,r,e],sort_keys=True)
    strict=assess(p,r,e,full=True)
    check(not strict["conditional_historical"] and not strict["publish"] and not strict["ready"],strict)
    result=assess_closed_only(p,r,e)
    check(result["closed_only"] and not result["ready"] and not result["publish"],result)
    check(result["ws_uncertain"]==238 and result["ws_rows_excluded"]>=238,result)
    check(all(v["ready"] and v["size"]==240 for v in result["periods"].values()),result)
    check(json.dumps([p,r,e],sort_keys=True)==raw,"no mutation in historical path")
    # Change every excluded trade price; the eight-period result is identical,
    # and no trade payload is used by the closed-bar analysis.
    altered=deepcopy(p)
    msg=json.loads(altered["frames"][-1]["raw"])
    for row in msg["data"]:row["p"]="100000"
    altered["frames"][-1]["raw"]=json.dumps(msg)
    check(assess_closed_only(altered,r,e)==result,"no WS price influence")
    for label,mutate in (
        ("wrong session",lambda p,r,e:e.update(session=99)),
        ("no post proof",lambda p,r,e:e.update(post=[])),
        ("clock discontinuity",lambda p,r,e:p.update(wall=p["wall"]+50)),
        ("true future trade",lambda p,r,e:p["frames"][-1].update(raw=trade(p["wall"]+5000))),
        ("wrong symbol",lambda p,r,e:p["frames"][-1].update(raw=trade(p["wall"]+950,"ETH-USDT"))),
        ("missing subscription",lambda p,r,e:p["frames"].pop(0)),
        ("invalid receipt order",lambda p,r,e:p["frames"][-1].update(elapsed=p["startElapsed"]-1)),
        ("missing risk request",lambda p,r,e:p["riskInputs"].pop("contracts")),
        ("missing REST period",lambda p,r,e:r.pop("1h")),
        ("one read",lambda p,r,e:r["1m"].pop()),
        ("duplicate bar",lambda p,r,e:r["1m"][0]["rows"].append(deepcopy(r["1m"][0]["rows"][-1]))),
        ("mismatched bars",lambda p,r,e:r["1m"][1]["rows"][-1].update(volume="99")),
        ("invalid OHLC",lambda p,r,e:r["1m"][1]["rows"][-1].update(high="1")),
        ("invalid clock",lambda p,r,e:r["1m"][1].update(receivedElapsed=0)),
        ("missing 19 evidence",lambda p,r,e:e.update(attempts=18)),
        ("ambiguous close",lambda p,r,e:r["1m"][0].update(end=r["1m"][0]["end"]+60000)),
        ("future funding",lambda p,r,e:p["riskInputs"]["fundingRate"]["raw"]["data"][0].update(fundingTime=p["wall"]+5000)),
    ):
        q,bars,proof=closed_only_fixture();mutate(q,bars,proof)
        out=assess_closed_only(q,bars,proof)
        check(not out["closed_only"] and not out["ready"] and not out["publish"],(label,out))


def main():
    p,r,e=full_fixture()
    old=check_live_recording(p,r)
    check(not old["ready"] and not old["publish"] and "超前557ms" in old["reason"],old)
    raw=json.dumps([p,r,e],sort_keys=True)
    new=assess(p,r,e,full=True)
    check(new["conditional_historical"] and not new["ready"] and not new["publish"],new)
    check(json.dumps([p,r,e],sort_keys=True)==raw,"no input mutation")
    for off in (-4000,-950,-100,0,557,855,950,1023,4000):
        a,b,c=full_fixture(off)
        o=assess(a,b,c,full=True)
        check(o["conditional_historical"] and not o["publish"] and not o["ready"],(off,o))
    a,b=prefix_fixture()
    v=check_live_prefix(a)
    check(not v["prefix_ok"] and "超前557ms" in v["reason"],v)
    v=assess(a,None,b,full=False)
    check(v["collection_allowed"] and not v["conditional_historical"] and not v["ready"] and not v["publish"],v)
    for offset in (0,400,557):
        altered=timing(a,offset,full=False)
        v=assess(a,None,altered,full=False)
        check(not v["collection_allowed"],(offset,v))
    for label,mutate in (
        ("missing pre",lambda p,r,e:e.update(pre=[])),
        ("missing post",lambda p,r,e:e.update(post=[])),
        ("wrong session",lambda p,r,e:e.update(session=99)),
        ("extra market reads",lambda p,r,e:e.update(attempts=20)),
        ("clock jump",lambda p,r,e:p.update(wall=p["wall"]+50)),
        ("corroboration jump",lambda p,r,e:e["network"][1].update(network=e["network"][1]["network"]+1000)),
        ("post disagreement",lambda p,r,e:[x.update(server=x["server"]+1000) for x in e["post"]]),
        ("missing REST elapsed",lambda p,r,e:r["1m"][0].pop("receivedElapsed")),
        ("wrong bar time",lambda p,r,e:r["1m"][0].update(end=r["1m"][0]["end"]-60000)),
        ("future funding",lambda p,r,e:p["riskInputs"]["fundingRate"]["raw"]["data"][0].update(fundingTime=p["wall"]+5000)),
        ("true future trade",lambda p,r,e:p["frames"][-1].update(raw=trade(p["wall"]+5000))),
        ("stale trade",lambda p,r,e:p["frames"][-1].update(raw=trade(p["wall"]-31000))),
        ("bad price",lambda p,r,e:r["1m"][1]["rows"][-1].update(volume="99")),
        ("missing ACK",lambda p,r,e:p["frames"].pop(0)),
    ):
        q,bars,proof=full_fixture();mutate(q,bars,proof)
        o=assess(q,bars,proof,full=True)
        check(not o["conditional_historical"] and not o["ready"] and not o["publish"],(label,o))
    rng=random.Random(20261228)
    for _ in range(1000):
        offset=rng.randint(-4000,4000);rtt=rng.randint(20,100)
        q=dict(session=1,startWall=BASE-offset,startElapsed=M,wall=BASE+70000-offset,elapsed=M+70000)
        anchor=anchor_for(q,timing(q,offset,rtt),full=True)
        check(anchor.lower_utc<=BASE<=anchor.upper_utc,"true anchor bounded")
        delta=rng.randint(0,70000);lo,hi=anchor.coordinates(BASE+delta-offset,M+delta)
        check(lo<=BASE+delta<=hi,"true event clock bounded")
    check_closed_only()
    print("REFERENCE SYNTHETIC",checks,"all passed; original receipt +557ms blocked, conditional full history only.")
    if len(sys.argv)==2:
        prefix,pre=prefix_fixture()
        cp,cr,ce=closed_only_fixture()
        with open(sys.argv[1],"w") as f:json.dump(dict(packet=p,periods=r,evidence=e,prefix=prefix,pre=pre,closed_packet=cp,closed_periods=cr,closed_evidence=ce),f,ensure_ascii=False)

if __name__=="__main__":main()

