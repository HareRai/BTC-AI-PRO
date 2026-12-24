"""Native-shaped recording mutations. All frames and candles simulated."""
import copy
import json
from app.market import STEPS
import live_core as core
from live_check import AT,clock,fresh_pair,kline,trade
from live_replay import check_live_recording

def fixture():
    clock[0]=AT
    start=AT-9000
    mono=100000
    frames=[]
    def frame(wall,raw):
        frames.append(dict(wall=wall,elapsed=mono+wall-start,raw=raw))
    for topic in core.TOPICS:
        frame(AT-8500,json.dumps(dict(code=0,id=topic)))
    frame(AT-8000,"Ping")
    frame(AT,trade())
    for period in STEPS:
        frame(AT,kline(period))
    raw={
      "contracts":{"code":0,"data":[dict(symbol="BTC-USDT",asset="BTC",currency="USDT",status=1,pricePrecision=1,
        quantityPrecision=4,size="0.0001",tradeMinQuantity="0.0001",tradeMinUSDT="2",maintainTime=0,offTime=0)]},
      "premiumIndex":{"code":0,"data":dict(symbol="BTC-USDT",markPrice="100",indexPrice="100",lastFundingRate="-0.0001",time=AT-100,nextFundingTime=AT+3600000)},
      "fundingRate":{"code":0,"data":[dict(symbol="BTC-USDT",fundingTime=AT-60000,fundingRate="0.0001")]}}
    inputs={k:dict(requested=AT-600,received=AT-100,raw=v) for k,v in raw.items()}
    packet=dict(riskInputs=inputs,session=1,startWall=start,startElapsed=mono,wall=AT,elapsed=mono+9000,frames=frames)
    return packet,{p:fresh_pair(p) for p in STEPS}


def check():
    packet,pairs=fixture()
    good=check_live_recording(packet,pairs)
    assert good["ready"] and not good["publish"] and good["subscriptions"]==9 and good["periods"]==8,good
    mutations={
        "missing ack":lambda p,r:p["frames"].pop(0),
        "missing heartbeat":lambda p,r:p["frames"].pop(9),
        "epoch adjusted":lambda p,r:p.update(wall=AT+1000),
        "message out of order":lambda p,r:p["frames"][-1].update(wall=AT-1),
        "wrong session":lambda p,r:p.update(session=0),
        "early REST":lambda p,r:r["1m"][0].update(requested=AT-8800),
        "missing second pair":lambda p,r:r["1m"].pop(),
        "old 5m close at capture":lambda p,r:r["5m"][0].update(end=r["5m"][0]["end"]-300000),
        "bad OHLC":lambda p,r:r["1m"][1]["rows"][-1].update(volume="99"),
        "future trade":lambda p,r:p["frames"][10].update(raw=trade(AT+1)),
        "stale trade":lambda p,r:p["frames"][10].update(raw=trade(AT-10001)),
        "missing WS period":lambda p,r:p["frames"].pop(),
        "missing funding endpoint":lambda p,r:p["riskInputs"].pop("fundingRate"),
        "early contract request":lambda p,r:p["riskInputs"]["contracts"].update(requested=AT-8800),
        "changed precision":lambda p,r:p["riskInputs"]["contracts"]["raw"]["data"][0].update(pricePrecision=2),
        "invalid mark":lambda p,r:p["riskInputs"]["premiumIndex"]["raw"]["data"].update(markPrice="0"),
        "funding future":lambda p,r:p["riskInputs"]["fundingRate"]["raw"]["data"][0].update(fundingTime=AT+1),
        "business error":lambda p,r:p["riskInputs"]["fundingRate"]["raw"].update(code=100410),
        "expired acquisition":lambda p,r:p.update(wall=AT+90000,elapsed=p["elapsed"]+90000),
    }
    results={"valid":good}
    for name,change in mutations.items():
        p,r=copy.deepcopy(packet),copy.deepcopy(pairs)
        change(p,r)
        out=check_live_recording(p,r)
        assert not out["ready"] and not out["publish"],(name,out)
        if name=="future trade":
            assert out["reason"]=="实时行情未就绪 · 逐笔成交时间比采集时间晚 1 毫秒，禁止使用未来报价",out
        if name=="stale trade":
            assert out["reason"]=="实时行情未就绪 · 逐笔成交已过去 10001 毫秒，超过 10 秒策略时效",out
        if name=="old 5m close at capture":
            assert out["reason"]=="5m 采集期间已出现新收盘，旧K线不可用于当前策略",out
        results[name]=out
    # A finite scheduling wait is useful only if the final raw evidence
    # itself passes the unchanged strict gate. No synthetic price injection in app.
    def later(p,ms):
        p["wall"]+=ms;p["elapsed"]+=ms
    p,r=fixture()
    p["frames"][10]["raw"]=trade(AT-10000)
    assert check_live_recording(p,r)["ready"],"exact 10 second limit"
    p["frames"][10]["raw"]=trade(AT-10001)
    assert not check_live_recording(p,r)["ready"]
    later(p,250)
    new=json.loads(trade(p["wall"]))
    new["data"][0]["t"]="2"
    p["frames"].append(dict(wall=p["wall"],elapsed=p["elapsed"],raw=json.dumps(new)))
    recovered=check_live_recording(p,r)
    assert recovered["ready"] and not recovered["publish"],recovered
    results["same session fresh trade after stale receipt"]=recovered
    p,r=fixture()
    p["frames"][10]["raw"]=trade(AT+250)
    assert not check_live_recording(p,r)["ready"],"future quote before actual wait"
    later(p,250)
    recovered=check_live_recording(p,r)
    assert recovered["ready"] and not recovered["publish"],recovered
    results["same raw future timestamp reaches actual capture time"]=recovered
    p,r=fixture()
    p["frames"][10]["raw"]=trade(AT+4000)
    later(p,3000)
    blocked=check_live_recording(p,r)
    assert not blocked["ready"] and not blocked["publish"] and "晚 1000 毫秒" in blocked["reason"],blocked
    results["still future after bounded wait"]=blocked
    print(json.dumps(results,ensure_ascii=False))
    return results


if __name__=="__main__":
    check()
