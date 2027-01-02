"""Offline synthetic two-session recovery proof. No network, strategy publication, or APK changes. Use original parser and original closed pair and risk field validators.
"""
import ast, json, sys, pathlib
from types import ModuleType
# Extract source verbatim from the tested checkout, as prepare_live.py does.
# Source-only proof, no installed backend dependencies or external API calls.
ROOT=pathlib.Path(__file__).resolve().parents[2]
PATHS=("backend/app/market.py","backend/app/quote_order.py","backend/app/candle_archive.py","backend/app/archive.py",
       "backend/app/collector.py","backend/app/stream.py","backend/app/strategy/config.py",
       "tools/runtime-risk-proof/live_observation.py","tools/runtime-risk-proof/live_replay.py",
       "backend/app/audit.py","tools/android-runtime-lab/assets/closed_feed.py")
S={name:(ROOT/name).read_text() for name in PATHS}
def module(name,code):
    m=ModuleType(name);m.__package__=name.rpartition(".")[0];sys.modules[name]=m;exec(code,m.__dict__);return m
def extract(path, names, cls=None):
    source=S[path];root=ast.parse(source)
    if cls:root=next(n for n in root.body if isinstance(n,ast.ClassDef) and n.name==cls)
    return [ast.get_source_segment(source,n) for n in root.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names]
def assign(path,names):
    source=S[path];return [ast.get_source_segment(source,n) for n in ast.parse(source).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
for p in ["app","app.strategy"]:module(p,"").__path__=[]
market=module("app.market",S["backend/app/market.py"].split("\nclass Market:")[0].replace("import httpx\n",""))
module("app.quote_order",S["backend/app/quote_order.py"])
module("app.candle_archive",S["backend/app/candle_archive.py"])
archive=module("app.archive","import time\nfrom decimal import Decimal\nfrom .candle_archive import normalize\nfrom .market import STEPS, SYMBOL, Invalid, bars\n"+"\n\n".join(extract("backend/app/archive.py",{"boundary","now","candle","equal"})))
collector="backend/app/collector.py"
core=module("live_core","import gzip, io, json, math, time\nfrom app.archive import now,boundary,candle\nfrom app.market import STEPS,SYMBOL,Invalid,number\nTOPIC='BTC-USDT@trade'\n"+"\n".join(assign(collector,{"TOPICS","TTL"}))+"\n\n"+"\n\n".join(extract("backend/app/stream.py",{"decode"})+extract(collector,{"quality"}))+"\n\nclass Core:\n"+"\n\n".join("    "+x for x in extract(collector,{"accept","publish","item","age","status"},"Collector")))
module("app.strategy.config","from dataclasses import asdict,dataclass\nfrom math import isfinite\nfrom decimal import Decimal as D\n"+"\n".join(assign("backend/app/strategy/config.py",{"WEIGHTS","VERSION","RISK_VERSION","NAMES","GATES","MODES"}))+"\n\n"+"\n\n".join(extract("backend/app/strategy/config.py",{"Rules"}))+"\nDEFAULT=Rules()\n")
# Inject only the exact existing methods extracted by the APK build, no fake
# approval functions. Storage and analysis/strategy engines are not exercised.
exec("class Archive:\n    "+extract("backend/app/archive.py",{"verified"},"Archive")[0],archive.__dict__)
module("closed_feed","import json\nfrom app.archive import Archive,boundary,equal\nfrom app.market import Invalid,STEPS\n"+ "\n".join(assign("tools/android-runtime-lab/assets/closed_feed.py",{"MIN_ROWS","MAX_ROWS"})+extract("tools/android-runtime-lab/assets/closed_feed.py",{"confirmed_period"})))
module("public_contract","from decimal import Decimal as D\nfrom app.market import SYMBOL\n"+"\n".join(assign("backend/app/strategy/config.py",{"TICK","STEP","MIN_VALUE"})+extract("backend/app/strategy/config.py",{"specification","contract"})))
module("public_fields","from decimal import Decimal\nfrom app.market import SYMBOL,Invalid,number,timestamp,quote\nfrom app.archive import now\n"+extract("backend/app/audit.py",{"check_fields"})[0])
obs=module("live_observation",S["tools/runtime-risk-proof/live_observation.py"])
replay=module("live_replay",S["tools/runtime-risk-proof/live_replay.py"])
from copy import deepcopy
# Clock deliberately 2s into a 5m boundary. Synthetic only. First and
# second sessions have distinct ids, wall and monotonic times and raw pairs.
BASE=1766649602000
assert BASE%300000==2000
ORDER=["1w","1d","4h","1h","30m","15m","5m","1m"]
def make(start, session, bad_at=None, bad_period="1h"):
    end=start+73000
    frames=[]
    def emit(offset, raw):
        frames.append({"wall":start+offset,"elapsed":start-BASE+offset,"raw":raw if isinstance(raw,str) else json.dumps(raw)})
    def bar(p,at,v):
        return {"code":0,"dataType":"BTC-USDT@kline_"+p,"s":"BTC-USDT","data":[{"T":archive.boundary(p,at),"o":"50000","h":"50010","l":"49990","c":"50001","v":v}]}
    for t in core.TOPICS:emit(0,{"code":0,"id":t})
    emit(0,"Ping")
    for t in [1000,20000,40000,60000,72000]:
        emit(t,"Ping")
        for k in ORDER:emit(t,bar(k,start+t,"10"))
        emit(t,{"code":0,"dataType":"BTC-USDT@trade","data":[{"s":"BTC-USDT","p":"50001","q":"0.0001","t":str(start+t),"T":start+t}]})
    if bad_at is not None:emit(bad_at,bar(bad_period,start+bad_at,"9.9"))
    frames.sort(key=lambda f:f["wall"])
    pairs={}; metadata={}; i=0
    for p in ORDER:
        if p=="1m":
            for name,data in [
                ("contracts",[{"symbol":"BTC-USDT","asset":"BTC","currency":"USDT","quantityPrecision":4,"pricePrecision":1,"status":1,"size":"0.0001","tradeMinQuantity":"0.0001","tradeMinUSDT":"2","maintainTime":0,"offTime":0}]),
                ("premiumIndex",{"symbol":"BTC-USDT","markPrice":"50001","indexPrice":"50002","lastFundingRate":"0.0001","nextFundingTime":end+3600000,"time":start+5000+3500*i}),
                ("fundingRate",[{"symbol":"BTC-USDT","fundingRate":"0.0001","fundingTime":start-3600000}])]:
                t=start+5000+3500*i;i+=1
                metadata[name]={"requested":t,"received":t+100,"raw":{"code":0,"data":data}}
        pages=[]
        for _ in range(2):
            t=start+5000+3500*i;i+=1
            boundary=archive.boundary(p,t);step=market.STEPS[p]
            rows=[{"time":boundary-step*j,"open":"50000","high":"50010","low":"49990","close":"50001","volume":"10"} for j in range(200,0,-1)]
            pages.append({"requested":t,"received":t+100,"end":boundary,"rows":rows})
        pairs[p]=pages
    assert i==19
    return {"startWall":start,"startElapsed":start-BASE,"wall":end,"elapsed":end-BASE,"session":session,"frames":frames,"riskInputs":metadata},pairs
base,pairs=make(BASE,1)
# An independent second attempt after 5m+ next stable boundary deliberately
# uses new raw frames and independent current pages. No retained evidence.
fresh,newpairs=make(BASE+600000,2)
results=[]
def expected(label,p,rows,ready):
    result=replay.check_live_recording(p,rows)
    assert result["ready"] is ready and result["publish"] is False,(label,result)
    results.append({"case":label,"ready":ready,"reason":result["reason"]})
    return result
expected("original clean control",base,pairs,True)
# Native buffer ids are local to their instances: two separate sockets can
# both be generation 1. Old timestamps/pairs must still be rejected.
same_id=deepcopy(fresh);same_id["session"]=base["session"]
expected("new clean socket with reused instance-local numeric id",same_id,newpairs,True)
expected("new socket with reused numeric id but old REST",same_id,pairs,False)
for period in market.STEPS:
    broken,broken_pairs=make(BASE,1,bad_at=41000,bad_period=period)
    r=expected(period+" first independent session regression",broken,broken_pairs,False)
    assert "成交量倒退" in r["reason"]
    expected(period+" new independent session clean control",fresh,newpairs,True)
    # Reconstruction tricks must not work: same session bad frame still fails
    expected(period+" first session with second session REST",broken,newpairs,False)
    mix=deepcopy(newpairs);mix[period]=deepcopy(broken_pairs[period])
    expected(period+" new session with old period REST",fresh,mix,False)
    mix=deepcopy(newpairs);mix[period][0]=deepcopy(broken_pairs[period][0])
    expected(period+" old half-pair",fresh,mix,False)
    p=deepcopy(fresh);p["frames"]=deepcopy(broken["frames"])+p["frames"]
    expected(period+" appended old session frames",p,newpairs,False)
for name in fresh["riskInputs"]:
    p=deepcopy(fresh);p["riskInputs"][name]=deepcopy(base["riskInputs"][name])
    expected("old risk "+name,p,newpairs,False)
# Original expiry, heartbeat, required fields, exact timestamps are unchanged.
p=deepcopy(fresh);p["frames"]=[f for f in p["frames"] if f["raw"]!="Ping" or f["wall"]==p["startWall"]]
expected("new session missing heartbeat",p,newpairs,False)
p=deepcopy(fresh);p["frames"]=[f for f in p["frames"] if 'kline_4h' not in f["raw"] or '"id"' in f["raw"]]
expected("new session missing forming period",p,newpairs,False)
p=deepcopy(fresh);p["frames"]=[f for f in p["frames"] if '"dataType": "BTC-USDT@trade"' not in f["raw"]]
expected("new session missing trade",p,newpairs,False)
p=deepcopy(fresh);p["wall"]+=96000;p["elapsed"]+=96000
expected("new session deadline exceeded",p,newpairs,False)
p=deepcopy(fresh);p["frames"][-1]["wall"]+=2000
expected("new session inconsistent frame clock",p,newpairs,False)
p=deepcopy(fresh);r=deepcopy(newpairs);r["1m"][1]["rows"][-1]["volume"]="999"
expected("new session mismatched closed pair",p,r,False)
p=deepcopy(fresh);r=deepcopy(newpairs);del r["1m"]
expected("new session missing pair",p,r,False)
print(json.dumps({"synthetic_only":True,"cases":len(results),"passed":len(results),"results":results},ensure_ascii=False,indent=2))
