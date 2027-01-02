"""Synthetic input mutation proof. No account, live trades or strategy release."""
import copy
import json
import live_core as core
import public_fields as public
from live_check import complete, clock, AT
from risk_inputs import RiskInputs

public.now=core.now
SETTINGS={"capital":"20000","risk":"1","cap":"150","min_rr":"1","notional":"30000",
          "leverage":"2","fee":"0.05","slip":"0.02","funding":"0.01","max_rank":"98",
          "max_active":2,"minutes":15,"shares":[50,30,20],
          "enabled":["趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"]}
RAW={
 "contracts":{"code":0,"data":[dict(symbol="BTC-USDT",asset="BTC",currency="USDT",status=1,pricePrecision=1,
    quantityPrecision=4,size="0.0001",tradeMinQuantity="0.0001",tradeMinUSDT="2",maintainTime=0,offTime=0)]},
 "premiumIndex":{"code":0,"data":dict(symbol="BTC-USDT",markPrice="100",indexPrice="100",lastFundingRate="-0.0001",
    time=AT-10,nextFundingTime=AT+3600000)},
 "fundingRate":{"code":0,"data":[dict(symbol="BTC-USDT",fundingTime=AT-60000,fundingRate="0.0001")]}
}


def check():
    results={}
    def make():
        o,sid=complete()
        r=RiskInputs()
        for name,raw in RAW.items():
            assert r.accept(o,sid,name,AT-500,AT,raw),name
        return o,sid,r
    def record(name,o,sid,r,expected):
        v=r.view(o,sid)
        assert v["ready"] is expected and not v["publish"],(name,v)
        results[name]=v.get("reason","ready")
    o,sid,r=make()
    record("no default user risk profile",o,sid,r,False)
    r.configure(SETTINGS)
    record("validated explicit simulated profile",o,sid,r,True)
    assert r.view(o,sid)["funding"]["future"] is None
    assert r.view(o,sid)["funding"]["indicative"]=="-0.0001"
    assert r.view(o,sid)["funding"]["settled"]["fundingRate"]=="0.0001"
    results["indicative differs from settled, future remains unknown"]="ready"
    raw=copy.deepcopy(RAW["contracts"])
    raw["data"].insert(0,{"symbol":"UNRELATED-USDT"})
    assert r.accept(o,sid,"contracts",AT-500,AT,raw)
    record("contract list selects only exact BTC-USDT",o,sid,r,True)
    cases=[
      ("contract price precision","contracts",lambda x:x["data"][0].update(pricePrecision=2)),
      ("contract quantity precision","contracts",lambda x:x["data"][0].update(quantityPrecision=3)),
      ("contract inactive","contracts",lambda x:x["data"][0].update(status=0)),
      ("contract min quantity","contracts",lambda x:x["data"][0].update(tradeMinQuantity="0.001")),
      ("contract min value","contracts",lambda x:x["data"][0].update(tradeMinUSDT="5")),
      ("contract maintenance","contracts",lambda x:x["data"][0].update(maintainTime=AT)),
      ("wrong contract","contracts",lambda x:x["data"][0].update(symbol="ETH-USDT")),
      ("duplicate contract","contracts",lambda x:x["data"].append(copy.deepcopy(x["data"][0]))),
      ("invalid mark","premiumIndex",lambda x:x["data"].update(markPrice="0")),
      ("invalid index","premiumIndex",lambda x:x["data"].update(indexPrice="NaN")),
      ("infinite funding","premiumIndex",lambda x:x["data"].update(lastFundingRate="Infinity")),
      ("expired settlement","premiumIndex",lambda x:x["data"].update(nextFundingTime=AT)),
      ("future timestamp","premiumIndex",lambda x:x["data"].update(time=AT+1)),
      ("stale observation","premiumIndex",lambda x:x["data"].update(time=AT-150001)),
      ("wrong currency funding","fundingRate",lambda x:x["data"][0].update(symbol="ETH-USDT")),
      ("future settlement history","fundingRate",lambda x:x["data"][0].update(fundingTime=AT+1)),
      ("duplicate settlement","fundingRate",lambda x:x["data"].append(copy.deepcopy(x["data"][0]))),
      ("bad business code","contracts",lambda x:x.update(code=100410)),
      ("string code","contracts",lambda x:x.update(code="0"))
    ]
    for label,name,change in cases:
        o,sid,r=make(); r.configure(SETTINGS)
        raw=copy.deepcopy(RAW[name]); change(raw)
        assert not r.accept(o,sid,name,AT-500,AT,raw),label
        record(label,o,sid,r,False)
    o,sid,r=make();r.configure(SETTINGS)
    assert not r.accept(o,sid,"contracts",AT-99999,AT,RAW["contracts"])
    record("request predates session",o,sid,r,False)
    o,sid,r=make();r.configure(SETTINGS)
    record("different session id",o,sid+1,r,False)
    clock[0]=AT+150001
    record("premium input expires",o,sid,r,False)
    o,sid,r=make();r.configure(SETTINGS)
    o.closed(sid)
    record("disconnected",o,sid,r,False)
    o,sid,r=make();r.configure(SETTINGS)
    try:
        r.configure(SETTINGS|{"capital":"NaN"})
    except ValueError:
        pass
    else:
        raise AssertionError("invalid profile")
    record("invalid reconfiguration clears previous profile",o,sid,r,False)
    o,sid,r=make();r.configure(SETTINGS)
    clock[0]=AT+10001
    record("risk inputs cannot bypass stale quote",o,sid,r,False)
    print(json.dumps(results,ensure_ascii=False))
    return results


if __name__=="__main__":
    check()
