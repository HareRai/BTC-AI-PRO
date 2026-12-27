"""Validate a bounded, closed foreground native recording with original gates.

This produces only a historical acquisition diagnostic, never a current
tradable signal. The native connection is closed when the diagnostic appears.
"""
from types import SimpleNamespace
import live_core as core
from live_observation import Observation
from app.market import Invalid, STEPS, timestamp
from app.archive import boundary
from public_contract import contract
import public_fields

MAX_FRAME=1048576
MAX_BYTES=8*1024*1024
MAX_FRAMES=4096


def check_live_prefix(packet):
    """Read-budget preflight only. Never an admission or strategy decision."""
    return _check_live_recording(packet, None, prefix_only=True)


def check_live_recording(packet, periods, profile=None, inspection=None):
    return _check_live_recording(packet, periods, profile, inspection)


def _check_live_recording(packet, periods, profile=None, inspection=None, *, prefix_only=False):
    def fail(reason):
        result={"ready":False,"reason":reason,"publish":False}
        if prefix_only:
            result["prefix_ok"]=False
        if profile is not None:
            result["shadow"]={"state":"行情准入未通过"}
        return result
    old_now,old_time,old_public=core.now,core.time,public_fields.now
    old_candle=core.candle
    boundary_detail=None

    def diagnose_candle(period, row, received, source):
        # Record just the exact row rejected by the original candle parser.
        # Never infer the offending row by scanning the rest of the message.
        # No clock adjustment, acceptance change, raw payload or quote export.
        nonlocal boundary_detail
        try:
            return old_candle(period,row,received,source)
        except Invalid as exc:
            if exc.args==("boundary",) and period in STEPS:
                t=row.get("time")
                if (type(t) is int and type(received) is int
                    and 1500000000000<=t<=min(received+5000,9999999999999)
                    and 1500000000000<=received<=9999999999999):
                    offset=345600000 if period=="1w" else 0
                    remainder=(t-offset)%STEPS[period]
                    ahead=max(0,t-received)
                    boundary_detail=f"{period} 开盘{t} 接收{received} 周期偏{remainder}ms 超前{ahead}ms"
            raise

    try:
        core.candle=diagnose_candle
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
        if not prefix_only and (not isinstance(periods,dict) or set(periods)!=set(STEPS)):
            return fail("收盘周期不完整")
        clock=[start]
        core.now=lambda: clock[0]
        core.time=SimpleNamespace(time=lambda:clock[0]/1000)
        public_fields.now=core.now
        o=Observation()
        sid=o.opened(lambda _:None)
        ack_at=None
        wall_prev,mono_prev=start,mono
        bytes_=0
        for index,f in enumerate(frames,1):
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
            boundary_detail=None
            if not o.feed(sid,raw):
                diagnostic=o.last_failure or "会话不可用"
                if boundary_detail is not None:
                    diagnostic+=" · "+boundary_detail
                return fail(f"第 {index} 条WebSocket消息核验失败 · {diagnostic}")
            if ack_at is None and o.state=="connected":
                ack_at=wall
            wall_prev,mono_prev=wall,offset
        if ack_at is None:
            return fail("九频道订阅未全部确认")
        clock[0]=end
        if prefix_only:
            if not o.last_ping or not 0<=end-o.last_ping<=25000:
                return fail("初始连接心跳缺失或超时")
            # Even this positive result is explicitly not admission. The full
            # replay still rechecks every original frame, all REST pairs,
            # required risk inputs and exact strategy freshness.
            return {"prefix_ok":True,"ready":False,"publish":False,
                    "reason":"初始消息核验通过，仅允许继续读取"}
        for period in STEPS:
            pair=periods[period]
            if not isinstance(pair,list) or len(pair)!=2 or any(page["requested"]<ack_at for page in pair):
                return fail(period+" 收盘双次读取早于订阅确认或缺失")
            if any(page.get("end") != boundary(period,end) for page in pair):
                return fail(period+" 采集期间已出现新收盘，旧K线不可用于当前策略")
            if not o.reconciled(sid,period,pair):
                return fail(period+" 收盘双次核验失败")
        inputs=packet.get("riskInputs")
        required={"contracts","premiumIndex","fundingRate"}
        if not isinstance(inputs,dict) or set(inputs)!=required:
            return fail("同会话合约或资金费证据缺失")
        for name in sorted(required):
            row=inputs[name]
            requested,received,raw=(row[k] for k in ("requested","received","raw"))
            if (type(requested) is not int or type(received) is not int or
                not ack_at<=requested<=received<=end or received-requested>12000 or
                type(raw.get("code")) is not int or raw["code"]!=0):
                return fail(name+" 请求时间或业务码异常")
            data=raw["data"]
            if name=="contracts":
                contract(data,received)
                if not 0<=end-received<=3600000:
                    return fail("合约规则过期")
            elif name=="premiumIndex":
                premium=public_fields.check_fields(name,data)
                stamp=timestamp(premium["time"],end) if premium.get("time") is not None else received
                if (not 0<=end-stamp<=core.TTL[name] or type(premium["nextFundingTime"]) is not int
                    or premium["nextFundingTime"]<=end):
                    return fail("标记价格或资金费时间异常")
            else:
                if not isinstance(data,list) or not 0<len(data)<=10:
                    return fail("资金费历史缺失")
                public_fields.check_fields(name,data)
                if (any(type(r["fundingTime"]) is not int or r["fundingTime"]>end for r in data)
                    or len({r["fundingTime"] for r in data})!=len(data)
                    or not 0<=end-received<=core.TTL[name]):
                    return fail("资金费历史时间或重复异常")
        result=o.capture(sid)
        if not result["ready"]:
            return fail("实时行情未就绪 · "+result.get("detail",result["reason"]))
        output={"ready":True,"reason":"采集结束时实时行情门通过（连接已结束，不是当前策略）",
                "subscriptions":len(o.acks),"periods":len(o.records),"frames":len(frames),"risk_inputs":3,
                "as_of":end,"publish":False}
        if inspection is not None:
            # Trusted local module callback only, never an input-provided callable.
            output["inspection"]=inspection(o,sid,inputs,clock)
            return output
        if profile is not None:
            # Imported only in the independent risk runtime, never by the
            # already working base observer. This is a replay at end, not a
            # decision asserted live after the native socket closed.
            from risk_inputs import RiskInputs
            from shadow_eval import evaluate
            r=RiskInputs()
            try:
                r.configure(profile)
            except (ValueError,TypeError):
                output["shadow"]={"state":"未配置或配置无效"}
                return output
            if r.profile is None or not all(r.accept(o,sid,name,row["requested"],row["received"],row["raw"])
                                          for name,row in inputs.items()):
                output["shadow"]={"state":"风险输入未通过"}
                return output
            if not r.view(o,sid)["ready"]:
                output["shadow"]={"state":"风险输入未通过"}
                return output
            try:
                decision=evaluate(o,r,sid)
                # Do not export reasons or candidate details derived from a
                # private reference profile. Only a conservative diagnostic.
                if decision.get("publish") is not False:
                    raise ValueError("publication forbidden")
                allowed=decision.get("reason")=="候选通过独立校验；持久化发布门仍未开放"
                output["shadow"]={"state":"影子候选校验通过但未发布" if allowed else "无合格候选或风控拒绝"}
            except Exception:
                output["shadow"]={"state":"影子计算异常"}
        return output
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError, AttributeError):
        return fail("实时证据形式异常")
    finally:
        core.now=old_now
        core.time=old_time
        public_fields.now=old_public
        core.candle=old_candle

