"""Synthetic risk parity only. No market requests, live account, or database publication."""
from copy import deepcopy
from decimal import Decimal as D
from pydantic import ValidationError
from app.strategy.config import Profile, DEFAULT
from app.strategy.engine import build, choose
from app.strategy.lifecycle import advance
from app.strategy.signals import detect
from app.strategy.validation import publication, PublicationError

def run_case(c):
    a=deepcopy(c["frame"])
    at, quote, rule, params = (c[k] for k in ("at","quote","contract","params"))
    profile=Profile(**params)
    signals=detect(a,DEFAULT)
    chosen=next(s for s in signals if s["name"]==c["name"] and s["side"]==c["side"])
    ticket=build(a,chosen,quote,rule,at,profile,DEFAULT,{})
    publication(ticket,signals,a,profile,DEFAULT,at,quote,rule)
    assert ticket["plan"]["stop"] * c["side"] < ticket["plan"]["entry"] * c["side"]
    assert all(t*c["side"]>ticket["plan"]["entry"]*c["side"] for t in ticket["plan"]["targets"])
    blocks={}
    for key,bad in {
        "stale": quote | {"time":at-DEFAULT.freshness-1},
        "future": quote | {"time":at+1},
        "REST_only":quote | {"source":"BingX REST"},
    }.items():
        blocked,_=choose(a,[chosen],bad,rule,at,profile,DEFAULT,{})
        assert blocked is None,key
        blocks[key]=True
    for key,p in {
        "missing_profile":None,"small_budget":Profile(**(params|{"cap":"0.01"})),
        "min_ratio":Profile(**(params|{"min_rr":"4"})),
        "excess_volatility":Profile(**(params|{"max_rank":"20"})),
    }.items():
        blocked,_=choose(a,[chosen],quote,rule,at,p,DEFAULT,{})
        assert blocked is None,key
        blocks[key]=True
    for key,corrupt in {
        "side":ticket|{"side":-c["side"]},
        "entry":ticket|{"plan":ticket["plan"]|{"entry":ticket["plan"]["entry"]+D(1)}},
        "stop":ticket|{"plan":ticket["plan"]|{"stop":ticket["plan"]["stop"]+D(1)}},
        "take_profit":ticket|{"plan":ticket["plan"]|{"targets":[D(1)]}},
        "quantity":ticket|{"risk":ticket["risk"]|{"quantity":ticket["risk"]["quantity"]*D(2)}},
        "expiry":ticket|{"expires":at},
    }.items():
        try:
            publication(corrupt,signals,a,profile,DEFAULT,at,quote,rule)
        except PublicationError as exc:
            assert exc.detail["blocking"]
            blocks[key]=exc.detail
        else: raise AssertionError(key)
    for key,changed in {
        "changed_rules":rule | {"quantityPrecision":2},
        "stale_rules":rule | {"checked":at-3600001},
    }.items():
        assert choose(a,[chosen],quote,changed,at,profile,DEFAULT,{})[0] is None,key
        blocks[key]=True
    for key,mut in (("conflict",lambda x:x.update(critical_conflict=True)),
                    ("missing_frame",lambda x:x["frames"].pop("1m")),
                    ("missing_history",lambda x:x["frames"]["1m"]["candles"].pop())):
        bad=deepcopy(a)
        mut(bad)
        assert choose(bad,[chosen],quote,rule,at,profile,DEFAULT,{})[0] is None,key
        blocks[key]=True
    expiry=advance(ticket,"等待入场",ticket["expires"],None,None)
    loss=advance(ticket,"入场条件满足",at,None,None)
    assert expiry=="已过期" and loss=="监控暂停"
    return {"label":c["label"],"ticket":ticket,"blocks":blocks,"lifecycle":[expiry,loss]}

def check_profiles(params):
    # Close attention to boundary conditions and types; never replace the project model.
    variants=[
        {"capital":"NaN"},{"capital":"Infinity"},{"risk":"0"},{"risk":"100.00000001"},
        {"leverage":"0.999"},{"leverage":"101"},{"fee":"5.1"},{"slip":"5.1"},
        {"funding":"10.01"},{"max_active":"1"},{"max_active":True},{"minutes":0},
        {"minutes":61},{"shares":[40,30,20]},{"shares":[0,50,50]},
        {"enabled":[]},{"enabled":["不存在的策略"]},{"enabled":params["enabled"]*2},
        {"unknown":1},{"capital":"1.123456789"},{"capital":"1000000001"},
        {"risk":"100"},{"leverage":"1"},{"fee":"5"},{"minutes":60},{"max_active":6},
        {"capital":"0.00000001"},{"capital":"1000000000"},
    ]
    result=[]
    for i,v in enumerate(variants):
        try:
            p=Profile(**(params|v))
            result.append({"index":i,"ok":True,"profile":p.model_dump(mode="json"),
                           "budget":p.budget})
        except ValidationError: result.append({"index":i,"ok":False})
    return result
