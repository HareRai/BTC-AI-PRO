"""Synthetic complete raw bar chain and fail-closed shadow decision checks."""
import copy
import json
import live_core as core
import app.analysis.service as svc
from app.market import STEPS
from input_check import RAW, SETTINGS
from live_check import complete, clock, AT, fresh_pair
from risk_inputs import RiskInputs
from shadow_eval import evaluate


def ready():
    o,sid=complete()
    for period in STEPS:
        pair=fresh_pair(period)
        # Deterministic non-flat OHLC/volume, explicitly simulated.
        rows=pair[0]["rows"]
        for j,row in enumerate(rows):
            close=100+j/10+(j%17)/5
            row.update(open=str(close),high=str(close+1),low=str(close-1),close=str(close),volume=100+j%17)
        pair[1]["rows"]=copy.deepcopy(rows)
        assert o.reconciled(sid,period,pair)
    r=RiskInputs()
    for name,raw in RAW.items():
        assert r.accept(o,sid,name,AT-500,AT,raw)
    r.configure(SETTINGS)
    return o,sid,r


def check():
    result={}
    def record(name,o,sid,r):
        v=evaluate(o,r,sid)
        assert v["publish"] is False and v["decision"]=="观望或未开放"
        assert not set(v)&{"ticket","side","plan","quantity","stop","targets"}
        result[name]=v
        return v
    o,sid,r=ready()
    res=record("eight real-engine simulated OHLC inputs",o,sid,r)
    assert res["mode"]=="正式" and res["freshness"]=="live" and res["periods"]==8
    assert res["analysis_validity"] and not res["missing"],res
    o,sid,r=ready();r.configure(None)
    assert record("missing profile",o,sid,r)["reason"]=="risk profile not configured"
    o,sid,r=ready();clock[0]+=10001
    assert "quote" in record("old trade",o,sid,r)["reason"]
    o,sid,r=ready();o.closed(sid)
    assert record("dropped session",o,sid,r)["reason"]=="disconnected"
    o,sid,r=ready();r.observed.pop("contracts")
    assert record("missing verified contract",o,sid,r)["reason"]=="risk inputs missing/stale"
    # Inject actual concurrent state invalidation after original Engine.run;
    # assert no result can be used if decision clock or profile changes.
    original=svc.Engine.run
    for name,change in [
        ("session race",lambda o,sid,r:o.closed(sid)),
        ("quote age race",lambda o,sid,r:clock.__setitem__(0,AT+10001)),
        ("risk profile race",lambda o,sid,r:r.configure(None)),
        ("candle revision race",lambda o,sid,r:o.records["1m"].pop()),
    ]:
        o,sid,r=ready()
        def raced(*args,**kw):
            v=original(*args,**kw)
            change(o,sid,r)
            return v
        try:
            svc.Engine.run=raced
            assert record(name,o,sid,r)["reason"]=="计算期间行情或风险参数变化"
        finally:
            svc.Engine.run=original
    print(json.dumps(result,ensure_ascii=False))
    return result


if __name__=="__main__":
    check()
