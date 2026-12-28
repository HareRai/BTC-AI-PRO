"""Native-shaped recording mutations. All frames and candles simulated."""
import copy
import json
from app.market import STEPS
import live_core as core
from live_check import AT,clock,fresh_pair,kline,trade
from live_replay import check_live_recording, check_live_prefix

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
    # Diagnostic-only replay: exactly the previously rejected inputs still
    # fail closed. A correct session is the positive control. No raw network
    # text may leave this validator as part of the error label.
    def raw_at(p,index,raw):
        p["frames"][index]["raw"]=raw
    def append_frame(p,raw,delta=0):
        p["wall"]+=delta
        p["elapsed"]+=delta
        p["frames"].append(dict(wall=p["wall"],elapsed=p["elapsed"],raw=raw))
    def late_ack(p):
        p["startWall"]-=20001
        p["startElapsed"]-=20001
    def regression(p):
        obj=json.loads(kline("1m"))
        obj["data"][0]["v"]="9"
        append_frame(p,json.dumps(obj))
    def modify_trade(p,key,value):
        obj=json.loads(trade())
        obj["data"][0][key]=value
        raw_at(p,10,json.dumps(obj))
    def modify_kline(p,key,value):
        obj=json.loads(kline("1m"))
        obj["data"][0][key]=value
        raw_at(p,11,json.dumps(obj))
    diagnoses=[
        ("late ack",late_ack,1,"订阅确认超过20秒"),
        ("heartbeat timeout",lambda p:append_frame(p,"Ping",17001),20,"距上次心跳超过25秒"),
        ("malformed JSON",lambda p:raw_at(p,10,"SECRET_TEST_ONLY_not_json"),11,"WebSocket消息不是合法JSON"),
        ("nonzero business code",lambda p:raw_at(p,10,json.dumps(dict(code=100410,msg="SECRET_TEST_ONLY"))),11,"WebSocket业务响应异常"),
        ("unsubscribed channel",lambda p:raw_at(p,10,json.dumps(dict(code=0,dataType="UNKNOWN",data=[{}]))),11,"消息频道尚未确认订阅"),
        ("duplicate ack",lambda p:raw_at(p,10,json.dumps(dict(code=0,id=core.TOPIC))),11,"未知或重复订阅确认"),
        ("bad trade type",lambda p:modify_trade(p,"T",str(AT)),11,"逐笔成交字段类型不合法"),
        ("stale trade frame",lambda p:modify_trade(p,"T",AT-30001),11,"逐笔成交时间超出消息校验范围"),
        ("future trade frame",lambda p:modify_trade(p,"T",AT+5001),11,"逐笔成交时间超出消息校验范围"),
        ("bad trade symbol",lambda p:modify_trade(p,"s","ETH-USDT"),11,"逐笔成交品种或价格不合法"),
        ("missing trade field",lambda p:raw_at(p,10,json.dumps(dict(code=0,dataType=core.TOPIC,data=[{}]))),11,"行情消息缺少必需字段"),
        ("invalid number",lambda p:modify_trade(p,"q","SECRET_TEST_ONLY"),11,"行情数值格式不合法"),
        ("bad kline opening instant",lambda p:modify_kline(p,"T",AT+1),12,f"K线时间不在周期边界或晚于接收时间 · 1m 开盘{AT+1} 接收{AT} 周期偏{(AT+1)%60000}ms 超前1ms"),
        ("invalid kline OHLC",lambda p:modify_kline(p,"h","90"),12,"K线开高低收关系不合法"),
        ("regressed forming volume",regression,20,"同一未收盘K线成交量倒退"),
    ]
    for name,mutate,index,label in diagnoses:
        p,r=fixture()
        mutate(p)
        out=check_live_recording(p,r)
        assert not out["ready"] and not out["publish"],(name,out)
        assert out["reason"]==f"第 {index} 条WebSocket消息核验失败 · {label}",(name,out)
        assert "SECRET_TEST_ONLY" not in json.dumps(out,ensure_ascii=False),out
        results["diagnostic "+name]=out
    # Prefix gate uses the identical raw parser but never asserts readiness.
    p,r=fixture()
    p["frames"]=p["frames"][:10]  # 9 ACKs and actual Ping, no trade/bar yet
    p["riskInputs"]={}
    initial=check_live_prefix(p)
    assert initial["prefix_ok"] and initial["ready"] is False and initial["publish"] is False,initial
    assert not check_live_recording(p,r)["ready"]
    results["prefix positive: no full admission"]=initial
    p,r=fixture()
    for key in ("riskInputs",):p.pop(key)
    assert check_live_prefix(p)["prefix_ok"] and not check_live_recording(p,r)["ready"]
    results["prefix cannot replace risk inputs"]="passed"
    for name,mutate,index,label in diagnoses:
        p,r=fixture()
        mutate(p)
        out=check_live_prefix(p)
        assert not out["prefix_ok"] and not out["ready"] and not out["publish"],(name,out)
        assert out["reason"]==f"第 {index} 条WebSocket消息核验失败 · {label}",(name,out)
        assert "SECRET_TEST_ONLY" not in json.dumps(out,ensure_ascii=False)
        results["prefix diagnostic "+name]=out
    p,r=fixture()
    p["frames"].pop(9)
    assert not check_live_prefix(p)["prefix_ok"]
    results["prefix missing Ping"]="blocked"
    p,r=fixture()
    p["wall"]+=17001;p["elapsed"]+=17001
    assert not check_live_prefix(p)["prefix_ok"]
    results["prefix heartbeat expires before capture"]="blocked"
    p,r=fixture()
    assert check_live_prefix(p)["prefix_ok"]
    p["frames"][-1]["raw"]="bad_after_prefix"
    assert not check_live_recording(p,r)["ready"]
    results["full replay still rejects later invalid frame"]="passed"
    # Both strict boundary failure types for each period, including Monday
    # offset for weekly candles. Verify the precise original failing row and
    # both public paths, without accepting or re-timing any synthetic candle.
    original_candle=core.candle
    from app.archive import boundary
    for period in STEPS:
        opening=boundary(period,AT)
        for case,stamp,received,remainder,ahead in [
            ("aligned future",opening,opening-1,0,1),
            ("off grid",opening+1,opening+2,1,0),
            ("both",opening+1,opening,1,1),
            ("too far",opening,opening-5001,0,5001),
        ]:
            p,r=fixture()
            start=received-9000; mono=100000
            p.update(startWall=start,startElapsed=mono,wall=received,elapsed=mono+9000)
            p["frames"]=[dict(wall=start,elapsed=mono,raw=json.dumps(dict(code=0,id=topic)))
                         for topic in core.TOPICS]
            p["frames"].append(dict(wall=start+1000,elapsed=mono+1000,raw="Ping"))
            obj=json.loads(kline(period))
            obj["data"][0]["T"]=stamp
            obj["data"][0]["extra"]="SECRET_TEST_ONLY"
            # Later invalid time in same array must not replace the receipt.
            obj["data"].append(dict(obj["data"][0],T=stamp+99))
            p["frames"].append(dict(wall=received,elapsed=mono+9000,raw=json.dumps(obj)))
            label="K线时间戳不合法" if case=="too far" else (
                f"K线时间不在周期边界或晚于接收时间 · {period} 开盘{stamp} 接收{received} 周期偏{remainder}ms 超前{ahead}ms")
            expected=f"第 11 条WebSocket消息核验失败 · {label}"
            for out in (check_live_prefix(p),check_live_recording(p,r)):
                assert not out["ready"] and not out["publish"] and not out.get("prefix_ok"),out
                assert out["reason"]==expected and len(out["reason"])<=120,out
                assert "SECRET_TEST_ONLY" not in str(out)
                assert core.candle is original_candle
            results[f"boundary detail {period} {case}"]="blocked"
    # A future-aligned rejected prefix is still a strict refusal, even if
    # an independent conditional clock diagnostic could explain the offset.
    # This is generated synthetic data, not a captured device record.
    p,r=fixture()
    event=boundary("1m",AT);received=event-557
    start=received-9000;mono=100000
    p.update(startWall=start,startElapsed=mono,wall=received,elapsed=mono+9000,riskInputs={})
    p["frames"]=[dict(wall=start,elapsed=mono,raw=json.dumps(dict(code=0,id=topic))) for topic in core.TOPICS]
    for i in range(33):
        d=100+i*100
        p["frames"].append(dict(wall=start+d,elapsed=mono+d,raw="Ping"))
    obj=json.loads(kline("1m"))
    obj["data"][0]["T"]=event
    p["frames"].append(dict(wall=received,elapsed=mono+9000,raw=json.dumps(obj)))
    assert len(p["frames"])==43
    expected=f"第 43 条WebSocket消息核验失败 · K线时间不在周期边界或晚于接收时间 · 1m 开盘{event} 接收{received} 周期偏0ms 超前557ms"
    frozen=json.dumps(p,sort_keys=True)
    for out in (check_live_prefix(p),check_live_recording(p,r)):
        assert not out["ready"] and not out["publish"] and not out.get("prefix_ok"),out
        assert out["reason"]==expected,out
    assert json.dumps(p,sort_keys=True)==frozen and core.candle is original_candle
    results["rejected prefix exact future frame remains strictly blocked"]="passed"
    # Outside the bounded displayable 13-digit epoch, retain the original
    # generic failure rather than echoing unusually large timestamp numbers.
    p,r=fixture()
    received=10_000_000_000_000
    start=received-9000; mono=100000
    p.update(startWall=start,startElapsed=mono,wall=received,elapsed=mono+9000)
    p["frames"]=[dict(wall=start,elapsed=mono,raw=json.dumps(dict(code=0,id=topic)))
                 for topic in core.TOPICS]
    p["frames"].append(dict(wall=start+1000,elapsed=mono+1000,raw="Ping"))
    obj=json.loads(kline("1m"));obj["data"][0]["T"]=received+1
    p["frames"].append(dict(wall=received,elapsed=mono+9000,raw=json.dumps(obj)))
    for out in (check_live_prefix(p),check_live_recording(p,r)):
        assert out["reason"]=="第 11 条WebSocket消息核验失败 · K线时间不在周期边界或晚于接收时间",out
        assert not out["ready"] and not out["publish"] and core.candle is original_candle,out
    results["oversized epoch receipt stays generic"]="blocked"
    # A later clean capture must not inherit the rejected-row diagnostic.
    p,r=fixture()
    assert check_live_recording(p,r)["ready"] and core.candle is original_candle
    results["clean capture after boundary rejection"]="ready"
    # Reproduce the observed 383ms ahead condition using synthetic OHLC
    # and real minute alignment. Never use the actual user's market values.
    # A deliberately different early volume/price must NOT leak into the
    # independent later valid update or produce a false regression.
    def early_case(ahead=383, replacement=100, edit=None, duplicate=False,
                   replacement_edit=None, include_early=True, duplicate_edit=None):
        p,r=fixture()
        opening=boundary("1m",AT)
        start=opening-9000;mono=100000
        p.update(startWall=start,startElapsed=mono,wall=AT,elapsed=mono+AT-start)
        p["frames"]=[]
        def emit(at,raw):
            p["frames"].append(dict(wall=at,elapsed=mono+at-start,raw=raw))
        for topic in core.TOPICS:emit(start,json.dumps(dict(code=0,id=topic)))
        emit(start+200,"Ping")
        early=json.loads(kline("1m"))
        early["data"][0].update(T=opening,o="900",h="905",l="890",c="900",v="99999")
        if edit:edit(early)
        if include_early:
            emit(opening-ahead,json.dumps(early))
            if duplicate:
                repeats=1 if duplicate is True else duplicate
                for j in range(1,repeats+1):
                    extra=copy.deepcopy(early)
                    extra["data"][0].update(v=str(100000+j),c="901")
                    if duplicate_edit:duplicate_edit(extra,early)
                    emit(opening-ahead+j,json.dumps(extra))
        if replacement is not None:
            later=json.loads(kline("1m"))
            later["data"][0]["T"]=opening
            if replacement_edit:replacement_edit(later)
            emit(opening+replacement,json.dumps(later))
        emit(opening+10000,"Ping");emit(opening+25000,"Ping")
        emit(AT,trade())
        for period in STEPS:emit(AT,kline(period))
        p["frames"].sort(key=lambda f:f["wall"])
        return p,r
    for ahead in (1,383,500):
        p,r=early_case(ahead)
        frozen=json.dumps(p,sort_keys=True)
        out=check_live_recording(p,r)
        assert out["ready"] and out["publish"] is False and out["isolated_1m_frames"]==1,out
        pre=check_live_prefix(p)
        assert pre["prefix_ok"] and not pre["ready"] and not pre["publish"],pre
        assert json.dumps(p,sort_keys=True)==frozen and core.candle is original_candle
        results[f"isolated {ahead}ms early with independent valid update"]=out
    p,r=early_case(383)
    assert not check_live_recording(p,r,profile={})["ready"]
    assert not check_live_recording(p,r,inspection=lambda *_:None)["ready"]
    results["private profile and inspection remain strictly rejected"]="blocked"
    p,r=early_case(include_early=False)
    assert check_live_recording(p,r)["ready"] and "isolated_1m_frames" not in check_live_recording(p,r)
    results["normal capture unchanged"]="ready"
    p,r=early_case(replacement=3000)
    assert check_live_recording(p,r)["ready"]
    results["exact 3s replacement deadline"]="ready"
    def alter(key,value):return lambda obj:obj["data"][0].update({key:value})
    # All repeated future observations remain discarded; an actual later
    # valid row is mandatory. The private-profile paths are still strict.
    for duplicate in (True,2,3):
        p,r=early_case(duplicate=duplicate)
        out=check_live_recording(p,r)
        assert out["ready"] and not out["publish"] and out["isolated_1m_frames"]==int(duplicate)+1,out
        assert check_live_prefix(p)["prefix_ok"]
        assert not check_live_recording(p,r,profile={})["ready"]
        assert not check_live_recording(p,r,inspection=lambda *_:None)["ready"]
        results[f"same boundary repeated discard {duplicate}"]="ready only with actual later frame"
    p,r=early_case(duplicate=True,duplicate_edit=lambda obj,early:obj.update(copy.deepcopy(early)))
    out=check_live_recording(p,r)
    assert out["ready"] and not out["publish"] and out["isolated_1m_frames"]==2,out
    results["identical future frame discarded, not reused"]="passed"
    rejected=[
        ("501ms future",dict(ahead=501)),
        ("no replacement",dict(replacement=None)),
        ("late replacement",dict(replacement=3001)),
        ("early replacement",dict(replacement=-1)),
        ("four repeats exceed per-boundary cap",dict(duplicate=4)),
        ("malformed repeated frame",dict(duplicate=True,duplicate_edit=lambda obj,early:obj["data"][0].update(v="NaN"))),
        ("repeated frame with invalid OHLC",dict(duplicate=True,duplicate_edit=lambda obj,early:obj["data"][0].update(h="0"))),
        ("repeated early without replacement",dict(duplicate=True,replacement=None)),
        ("repeated early late replacement",dict(duplicate=True,replacement=3001)),
        ("repeated early invalid replacement",dict(duplicate=True,replacement_edit=alter("v","-1"))),
        ("bad replacement OHLC",dict(replacement_edit=alter("h","90"))),
        ("bad replacement volume",dict(replacement_edit=alter("v","-1"))),
        ("off grid early",dict(edit=alter("T",boundary("1m",AT)+1))),
        ("wrong symbol early",dict(edit=lambda obj:obj.update(s="ETH-USDT"))),
        ("wrong code early",dict(edit=lambda obj:obj.update(code=100410))),
        ("wrong topic",dict(edit=lambda obj:obj.update(dataType=core.TOPIC))),
        ("ack id with data",dict(edit=lambda obj:obj.update(id=core.TOPIC))),
        ("multirow early",dict(edit=lambda obj:obj["data"].append(dict(obj["data"][0])))),
        ("numeric timestamp string",dict(edit=alter("T",str(boundary("1m",AT))))),
        ("early bad OHLC",dict(edit=alter("h","800"))),
        ("early abnormal range",dict(edit=alter("h","2000"))),
        ("early invalid volume",dict(edit=alter("v","NaN"))),
        ("early missing price",dict(edit=lambda obj:obj["data"][0].pop("c"))),
        ("early oversized decimal",dict(edit=alter("v","0"*129))),
        ("early nonstring decimal",dict(edit=alter("v",1))),
    ]
    for name,params in rejected:
        p,r=early_case(**params)
        for out in (check_live_recording(p,r),check_live_prefix(p)):
            assert not out["ready"] and not out["publish"] and not out.get("prefix_ok"),(name,out)
        results["early isolation "+name]="blocked"
    # Capture ends just before a replacement. Even a pending validly-shaped
    # quarantine cannot satisfy prefix or full admission.
    p,r=early_case(replacement=None)
    p["frames"]=p["frames"][:11]
    p["wall"]=p["frames"][-1]["wall"];p["elapsed"]=p["frames"][-1]["elapsed"]
    for out in (check_live_prefix(p),check_live_recording(p,r)):
        assert not out["ready"] and not out["publish"] and not out.get("prefix_ok"),out
        assert "尚未获得" in out["reason"],out
    results["pending before next actual frame"]="blocked"
    # Observe actual parser state separately: no early OHLC, volume, stats,
    # quote, or time can enter the forming cache. Later 1m values are the real
    # simulated later frame, not an advanced copy of the early one.
    from live_replay import _CollectionObservation
    p,r=early_case()
    old_now=core.now;old_time=core.time
    try:
        wall=[p["startWall"]]
        core.now=lambda:wall[0]
        from types import SimpleNamespace
        core.time=SimpleNamespace(time=lambda:wall[0]/1000)
        o=_CollectionObservation();sid=o.opened(lambda _:None)
        for i,f in enumerate(p["frames"][:12]):
            wall[0]=f["wall"]
            assert o.feed(sid,f["raw"]),(i,o.last_failure)
            if i==10:
                assert o.early_count==1 and o.early_open==boundary("1m",AT)
                assert "1m" not in o.forming and not o.cache and o.stats["1m"]==0
            if i==11:
                assert o.early_confirmed==1 and o.early_open is None
                assert o.forming["1m"]["volume"]=="10" and o.forming["1m"]["close"]=="100"
                assert o.forming["1m"]["updated"]==f["wall"] and o.stats["1m"]==1
        # Advance through two distinct minute openings; the actual recording
        # hard deadline limits coverage. Direct state also enforces a cap.
        opening=boundary("1m",AT)
        def ping(at):
            wall[0]=at;assert o.feed(sid,"Ping")
        def actual(opening,at):
            wall[0]=at
            obj=json.loads(kline("1m"));obj["data"][0]["T"]=opening
            return o.feed(sid,json.dumps(obj))
        for delta in (10000,30000,50000,59000):ping(opening+delta)
        assert actual(opening+60000,opening+60000-383)
        assert o.early_count==2 and o.early_open==opening+60000
        assert actual(opening+60000,opening+60100)
        assert o.early_confirmed==2 and o.early_open is None
        for delta in (80000,100000,119000):ping(opening+delta)
        assert not actual(opening+120000,opening+120000-383)
        assert "超过本轮隔离上限" in o.last_failure
        o.closed(sid);assert o.early_count==0 and o.early_open is None
        results["two independent minute boundaries and session cap"]="passed"
    finally:
        core.now=old_now;core.time=old_time
    results["future values discarded, real later row only"]="passed"
    # Repeated future values must not change any original cache, counters,
    # trade or forming state, nor extend the fixed 3-second deadline.
    p,r=early_case(duplicate=3)
    old_now=core.now;old_time=core.time
    try:
        w=[p["startWall"]]
        core.now=lambda:w[0]
        core.time=SimpleNamespace(time=lambda:w[0]/1000)
        o=_CollectionObservation();sid=o.opened(lambda _:None)
        for i,f in enumerate(p["frames"][:15]):
            w[0]=f["wall"]
            assert o.feed(sid,f["raw"]),(i,o.last_failure)
            if 10<=i<=13:
                assert o.early_count==1 and o.early_discarded==i-9
                assert o.early_pending_frames==i-9 and o.early_open==boundary("1m",AT)
                assert "1m" not in o.forming and not o.cache and o.stats["1m"]==0
            if i==14:
                assert o.early_confirmed==1 and o.early_open is None and o.early_pending_frames==0
                assert o.forming["1m"]["volume"]=="10" and o.forming["1m"]["close"]=="100"
                assert o.forming["1m"]["updated"]==f["wall"] and o.stats["1m"]==1
        o.closed(sid)
        assert o.early_discarded==0 and o.early_pending_frames==0
        results["four discarded future frames never enter parser state"]="passed"
    finally:
        core.now=old_now;core.time=old_time
    # Failure details cannot survive a newly opened connection.
    from live_observation import Observation
    o=Observation()
    clock[0]=AT
    sid=o.opened(lambda _:None)
    assert not o.feed(sid,"SECRET_TEST_ONLY") and o.last_failure=="WebSocket消息不是合法JSON"
    assert not o.records and not o.cache and not o.acks and o.ws is None
    sid=o.opened(lambda _:None)
    assert o.last_failure is None
    assert o.feed(sid,"Ping")
    results["new connection clears failure"]="passed"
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

