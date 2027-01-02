"""Deterministic simulated transport test: no real market or publishing."""
import copy
import gzip
import json
import live_core as core
from live_observation import Observation
from app.archive import boundary
from app.market import STEPS

AT = 1796083237000
clock = [AT]
core.now = lambda: clock[0]
# Original stream.decode uses time.time for trade time validation.
core.time = type("Clock", (), {"time": staticmethod(lambda: clock[0]/1000)})()


def message(topic, data, **extra):
    return json.dumps(dict(code=0,dataType=topic,data=data,**extra))


def fresh_pair(period):
    end = boundary(period, clock[0])
    rows = [dict(time=end-(240-j)*STEPS[period],open="100",high="101",low="99",
                 close="100",volume="10") for j in range(240)]
    return [dict(end=end,requested=AT-8000,received=AT-7000,rows=rows),
            dict(end=end,requested=AT-4000,received=AT-3000,rows=copy.deepcopy(rows))]


def trade(stamp=None, symbol="BTC-USDT"):
    return message(core.TOPIC,[{"s":symbol,"p":"100","q":"1","t":"1",
                                "T":clock[0] if stamp is None else stamp}])


def kline(period):
    return message("BTC-USDT@kline_"+period,
                   [{"T":boundary(period,clock[0]),"o":"100","h":"101","l":"99","c":"100","v":"10"}],
                   s="BTC-USDT")


def complete(skip_ack=None, skip_period=None, skip_pair=None, ping=True, trade_stamp=None):
    clock[0]=AT-9000
    sent=[]
    o=Observation()
    sid=o.opened(sent.append)
    clock[0]=AT
    for topic in core.TOPICS:
        if topic!=skip_ack:
            assert o.feed(sid,json.dumps(dict(code=0,id=topic)))
    if ping:
        assert o.feed(sid,"Ping") and sent==["Pong"]
    if skip_ack!=core.TOPIC:
        assert o.feed(sid,gzip.compress(trade(trade_stamp).encode()))
    for p in STEPS:
        if p!=skip_period and "BTC-USDT@kline_"+p!=skip_ack:
            assert o.feed(sid,kline(p))
        if p!=skip_pair:
            o.reconciled(sid,p,fresh_pair(p))
    return o,sid


def check():
    results={}
    def record(name,o,sid,expected):
        r=o.capture(sid)
        assert r["ready"] is expected and r["publish"] is False,(name,r)
        results[name]=r.get("reason","ready")
    o,sid=complete()
    record("valid nine subscriptions, ping, eight pairs and WS bars",o,sid,True)
    copyout=o.capture(sid)
    copyout["quote"]["data"]["price"]="999"
    assert o.capture(sid)["quote"]["data"]["price"]=="100"
    results["snapshot copies"]="ready"
    # Same-ms conflicting quotes cannot be resolved by receive order; later
    # fresh exchange time must independently pass all original gates.
    conflict=json.loads(trade())
    conflict["data"][0].update(t="2",p="101")
    assert o.feed(sid,json.dumps(conflict))
    record("same timestamp conflict revokes quote",o,sid,False)
    repeat=json.loads(trade())
    repeat["data"][0].update(t="3")
    assert o.feed(sid,json.dumps(repeat))
    record("same timestamp cannot resolve conflict",o,sid,False)
    clock[0]=AT+1
    newer=json.loads(trade(AT+1))
    newer["data"][0].update(t="4",p="102")
    assert o.feed(sid,json.dumps(newer))
    record("later trade restores only original strict gate",o,sid,True)
    for p in STEPS:
        o,sid=complete(skip_ack="BTC-USDT@kline_"+p)
        record("missing acknowledgement "+p,o,sid,False)
        o,sid=complete(skip_period=p)
        record("missing WS forming bar "+p,o,sid,False)
        o,sid=complete(skip_pair=p)
        record("missing independent REST pair "+p,o,sid,False)
    o,sid=complete(skip_ack=core.TOPIC)
    record("missing trade subscription",o,sid,False)
    o,sid=complete(ping=False)
    record("missing ping",o,sid,False)
    o,sid=complete(trade_stamp=AT-10001)
    record("strategy quote >10 seconds",o,sid,False)
    o,sid=complete(trade_stamp=AT+1)
    record("future trade",o,sid,False)
    o,sid=complete()
    assert not o.feed(sid,trade(symbol="ETH-USDT"))
    record("wrong symbol",o,sid,False)
    o,sid=complete()
    pair=fresh_pair("1m")
    pair[1]["rows"][-1]["volume"]="99"
    assert not o.reconciled(sid,"1m",pair)
    record("conflicting two REST reads",o,sid,False)
    o,sid=complete()
    clock[0]=AT+60000
    record("minute rollover",o,sid,False)
    o,sid=complete()
    o.closed(sid)
    record("disconnect",o,sid,False)
    new=o.opened(lambda _: None)
    assert not o.feed(sid,trade()) and not o.reconciled(sid,"1m",fresh_pair("1m"))
    record("new session cannot reuse prior snapshots",o,new,False)
    o,sid=complete()
    o.rate_limited(sid)
    record("rate limit closes and clears session",o,sid,False)
    o,sid=complete()
    o.feed(sid,json.dumps(dict(code=0,id=core.TOPIC)))
    record("duplicate acknowledgement",o,sid,False)
    o,sid=complete()
    clock[0]=AT+10001
    record("quote aged after capture",o,sid,False)
    o,sid=complete()
    assert not o.feed(sid,b"\x1f\x8b")
    record("truncated GZIP",o,sid,False)
    o,sid=complete()
    assert not o.feed(sid,"x"*1048577)
    record("oversize incoming text",o,sid,False)
    o,sid=complete()
    clock[0]=AT+25001
    assert not o.feed(sid,"Ping")
    record("heartbeat expired before new frame",o,sid,False)
    o,sid=complete(skip_ack=core.TOPIC)
    clock[0]=AT+20001
    assert not o.feed(sid,json.dumps(dict(code=0,id=core.TOPIC)))
    record("late subscription acknowledgement",o,sid,False)
    print(json.dumps(results,ensure_ascii=False))
    return results

if __name__=="__main__":
    check()
