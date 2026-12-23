"""Validate a bounded, closed foreground native recording with original gates.

This produces only a historical acquisition diagnostic, never a current
tradable signal. The native connection is closed when the diagnostic appears.
"""
from types import SimpleNamespace
import live_core as core
from live_observation import Observation
from app.market import STEPS

MAX_FRAME=1048576
MAX_BYTES=8*1024*1024
MAX_FRAMES=4096


def check_live_recording(packet, periods):
    fail=lambda reason: {"ready":False,"reason":reason,"publish":False}
    old_now,old_time=core.now,core.time
    try:
        start,mono,end,elapsed=(packet[k] for k in ("startWall","startElapsed","wall","elapsed"))
        if any(type(x) is not int for x in (start,mono,end,elapsed,packet["session"])):
            return fail("采集时间格式异常")
        if start<1500000000000 or mono<0 or packet["session"]<=0:
            return fail("采集身份异常")
        if not 0<=elapsed-mono<95000 or not 0<=end-start<=95000 or abs((end-start)-(elapsed-mono))>500:
            return fail("采集时间范围或系统时钟异常")
        frames=packet["frames"]
        if not isinstance(frames,list) or not 0<len(frames)<=MAX_FRAMES:
            return fail("实时消息数量异常")
        if not isinstance(periods,dict) or set(periods)!=set(STEPS):
            return fail("收盘周期不完整")
        clock=[start]
        core.now=lambda: clock[0]
        core.time=SimpleNamespace(time=lambda:clock[0]/1000)
        o=Observation()
        sid=o.opened(lambda _:None)
        ack_at=None
        wall_prev,mono_prev=start,mono
        bytes_=0
        for f in frames:
            wall,offset,raw=f["wall"],f["elapsed"],f["raw"]
            if (type(wall) is not int or type(offset) is not int or not isinstance(raw,str)
                or len(raw)>MAX_FRAME or not wall_prev<=wall<=end or not mono_prev<=offset<=elapsed
                or abs((wall-start)-(offset-mono))>500):
                return fail("实时消息顺序或时间异常")
            size=len(raw.encode("utf-8",errors="strict"))
            bytes_+=size
            if size>MAX_FRAME or bytes_>MAX_BYTES:
                return fail("实时消息大小异常")
            clock[0]=wall
            if not o.feed(sid,raw):
                return fail("实时连接内存在无效消息或超时")
            if ack_at is None and o.state=="connected":
                ack_at=wall
            wall_prev,mono_prev=wall,offset
        if ack_at is None:
            return fail("九频道订阅未全部确认")
        clock[0]=end
        for period in STEPS:
            pair=periods[period]
            if not isinstance(pair,list) or len(pair)!=2 or any(page["requested"]<ack_at for page in pair):
                return fail(period+" 收盘双次读取早于订阅确认或缺失")
            if not o.reconciled(sid,period,pair):
                return fail(period+" 收盘双次核验失败")
        result=o.capture(sid)
        if not result["ready"]:
            return fail("实时行情未就绪 · "+result["reason"])
        return {"ready":True,"reason":"采集结束时实时行情门通过（连接已结束，不是当前策略）",
                "subscriptions":len(o.acks),"periods":len(o.records),"frames":len(frames),
                "as_of":end,"publish":False}
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError, AttributeError):
        return fail("实时证据形式异常")
    finally:
        core.now=old_now
        core.time=old_time
