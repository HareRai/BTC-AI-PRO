"""Validate a bounded, closed foreground native recording with original gates.

This produces only a historical acquisition diagnostic, never a current
tradable signal. The native connection is closed when the diagnostic appears.
"""
from types import SimpleNamespace
import json
import live_core as core
from live_observation import Observation
from app.market import Invalid, STEPS, SYMBOL, number, timestamp
from app.archive import boundary
from app.strategy.config import DEFAULT
from public_contract import contract
import public_fields

MAX_FRAME=1048576
MAX_BYTES=8*1024*1024
MAX_FRAMES=4096


# A narrowly bounded, read-only collection diagnostic. A future frame is
# discarded, never re-timed or passed to the original market parser. The
# independent, later actual frame is the only possible forming evidence.
EARLY_1M_MS=500
EARLY_CONFIRM_MS=3000
MAX_EARLY_1M_PER_SESSION=2  # at most two distinct minute boundaries in a 95s recording
MAX_EARLY_FRAMES_PER_BOUNDARY=4  # bounded discard only; no OHLC or timestamp is reused


class _CollectionObservation(Observation):
    def reset(self):
        super().reset()
        self.early_open=None
        self.early_count=0
        self.early_confirmed=0
        self.early_pending_frames=0
        self.early_discarded=0

    def _early_candidate(self, raw, at):
        topic=SYMBOL+"@kline_1m"
        if not isinstance(raw,str) or topic not in raw or topic not in self.acks:
            return None
        try:
            msg=json.loads(raw)
            if (not isinstance(msg,dict) or type(msg.get("code")) is not int or msg["code"]!=0
                or msg.get("dataType")!=topic or msg.get("s")!=SYMBOL or msg.get("id") is not None):
                return None
            rows=msg.get("data")
            if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):
                return None
            row=rows[0]
            t=timestamp(row.get("T"),at)
            if not 0<t-at<=EARLY_1M_MS or t%STEPS["1m"]:
                return None
            # Do not hide invalid structure/OHLC under a timing exception.
            # Validate bounded public values, then discard every value.
            fields=[row.get(k) for k in ("o","h","l","c","v")]
            if not all(isinstance(v,str) and 0<len(v)<=128 for v in fields):
                return None
            o,h,low,c=(number(v) for v in fields[:4])
            number(fields[4],zero=True)
            if not low<=min(o,c)<=max(o,c)<=h or h>low*2:
                return None
            return t
        except (ValueError,KeyError,TypeError,ArithmeticError):
            return None

    def accept(self, raw):
        at=core.now()
        if self.early_open is not None and at>self.early_open+EARLY_CONFIRM_MS:
            raise Invalid("1m过早帧未及时获得独立合法更新")
        t=self._early_candidate(raw,at)
        if t is not None:
            if self.early_open is not None:
                # Repeated observations of the same future opening are not
                # forming evidence. Count and discard them; never restart the
                # original deadline or replace the expected opening.
                if t!=self.early_open:
                    raise Invalid("1m过早帧开盘冲突")
                if self.early_pending_frames>=MAX_EARLY_FRAMES_PER_BOUNDARY:
                    raise Invalid("1m过早帧超过单边界隔离上限")
            else:
                if self.early_count>=MAX_EARLY_1M_PER_SESSION:
                    raise Invalid("1m过早帧超过本轮隔离上限")
                self.early_open=t
                self.early_count+=1
                self.early_pending_frames=0
            self.early_pending_frames+=1
            self.early_discarded+=1
            return  # no original candle, cache, records, trade or heartbeat mutation
        super().accept(raw)
        if self.early_open is not None and at>=self.early_open:
            # Only the original parser's current, actually received, valid
            # forming row can resolve the isolation. No saved early payload.
            latest=self.forming.get("1m")
            if (latest and latest["time"]==self.early_open and latest["updated"]==at
                and latest["source"]=="BingX WS" and latest["closed"] is False):
                self.early_open=None
                self.early_pending_frames=0
                self.early_confirmed+=1


def check_live_prefix(packet):
    """Read-budget preflight only. Never an admission or strategy decision."""
    return _check_live_recording(packet, None, prefix_only=True, dual=isinstance(packet, dict) and packet.get("admissionMode") == "closed-dual-v1")


def check_live_recording(packet, periods, profile=None, inspection=None, *, dual=False):
    return _check_live_recording(packet, periods, profile, inspection, dual=dual)


def _check_live_recording(packet, periods, profile=None, inspection=None, *, prefix_only=False, dual=False):
    stage="PACKET"
    def fail(reason, diagnostic=None):
        result={"ready":False,"reason":reason,"publish":False}
        # The rolling inspection path keeps an exact bounded first gate.
        # Historical/prefix callers retain their original result contract.
        if inspection is not None:
            result["diagnostic"]=diagnostic or stage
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
        if (packet.get("admissionMode") != ("closed-dual-v1" if dual else None)
                or (not dual and "admissionMode" in packet)):
            return fail("准入协议不匹配")
        core.candle=diagnose_candle
        start,mono,end,elapsed=(packet[k] for k in ("startWall","startElapsed","wall","elapsed"))
        if any(type(x) is not int for x in (start,mono,end,elapsed,packet["session"])):
            return fail("采集时间格式异常")
        if start<1500000000000 or mono<0 or packet["session"]<=0:
            return fail("采集身份异常")
        if not 0<=elapsed-mono<95000 or not 0<=end-start<=95000 or abs((end-start)-(elapsed-mono))>500:
            return fail("采集时间范围或系统时钟异常")
        stage="FRAME"
        frames=packet["frames"]
        if not isinstance(frames,list) or not 0<len(frames)<=MAX_FRAMES:
            return fail("实时消息数量异常")
        if not prefix_only and (not isinstance(periods,dict) or set(periods)!=set(STEPS)):
            return fail("收盘周期不完整","PERIODS")
        clock=[start]
        core.now=lambda: clock[0]
        core.time=SimpleNamespace(time=lambda:clock[0]/1000)
        public_fields.now=core.now
        # Strict private-profile/inspection paths are unchanged. Prefix
        # never authorizes a strategy; it only permits bounded public reads.
        if dual:
            from dual_observation import DualObservation
            o=DualObservation()
        else:
            o=_CollectionObservation() if profile is None and inspection is None else Observation()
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
            return fail("逐笔成交通道订阅未确认" if dual else "九频道订阅未全部确认","ACK")
        isolated=getattr(o,"early_count",0)
        if getattr(o,"early_open",None) is not None or getattr(o,"early_confirmed",0)!=isolated:
            return fail("1m过早帧尚未获得独立合法更新")
        clock[0]=end
        if prefix_only:
            if not o.last_ping or not 0<=end-o.last_ping<=25000:
                return fail("初始连接心跳缺失或超时")
            # Even this positive result is explicitly not admission. The full
            # replay rechecks the complete recording (including isolation), all REST pairs,
            # required risk inputs and exact strategy freshness.
            return {"prefix_ok":True,"ready":False,"publish":False,
                    "reason":"初始消息核验通过，仅允许继续读取"}
        for period in STEPS:
            stage="PAIR_"+period+"_OTHER"
            pair=periods[period]
            if not isinstance(pair,list) or len(pair)!=2 or any(page["requested"]<ack_at for page in pair):
                return fail(period+" 收盘双次读取早于订阅确认或缺失","PAIR_"+period+"_ACK")
            if any(page.get("end") != boundary(period,end) for page in pair):
                return fail(period+" 采集期间已出现新收盘，旧K线不可用于当前策略","PAIR_"+period+"_ROLLOVER")
            if not o.reconciled(sid,period,pair):
                return fail(period+" 收盘双次核验失败","PAIR_"+period+"_"+(o.last_closed_failure or "OTHER"))
        stage="RISK_MISSING"
        inputs=packet.get("riskInputs")
        required={"contracts","premiumIndex","fundingRate"}
        if not isinstance(inputs,dict) or set(inputs)!=required:
            return fail("同会话合约或资金费证据缺失")
        for name in sorted(required):
            stage={"contracts":"RISK_CONTRACTS","premiumIndex":"RISK_PREMIUM","fundingRate":"RISK_FUNDING"}[name]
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
        stage="MARKET_OTHER"
        result=o.capture(sid)
        if not result["ready"]:
            market={"closed_coherence":"MARKET_COHERENCE","stale":"MARKET_STALE",
                    "gap":"MARKET_GAP","recovering":"MARKET_RECOVERING",
                    "quote/history gate":"MARKET_QUOTE_HISTORY","limited":"MARKET_LIMITED"}
            quote=o.item("price")
            detail = "MARKET_QUOTE_AMBIGUITY" if quote.get("reason")=="quote_order_ambiguity" else market.get(result["reason"],"MARKET_OTHER")
            # Diagnose only the same dual strict denial, without a clock
            # correction or an alternate quote. Keep ambiguity precedence.
            if dual and detail=="MARKET_STALE":
                if not o.last_ping or not 0<=end-o.last_ping<=25000:
                    detail="MARKET_HEARTBEAT_STALE"
                elif quote.get("source")=="BingX WS" and not quote.get("reason"):
                    if quote["time"]>end:
                        detail="MARKET_QUOTE_FUTURE"
                    elif end-quote["time"]>DEFAULT.freshness or end-quote["received"]>DEFAULT.freshness:
                        detail="MARKET_QUOTE_OLD"
            return fail("实时行情未就绪 · "+result.get("detail",result["reason"]),detail)
        output={"ready":True,"reason":"采集结束时实时行情门通过（连接已结束，不是当前策略）",
                "subscriptions":len(o.acks),"periods":len(o.records),"frames":len(frames),"risk_inputs":3,
                "as_of":end,"publish":False}
        if isolated:
            output["isolated_1m_frames"]=o.early_discarded
            output["reason"]+=f"；已隔离{o.early_discarded}条提前到达的1m帧，并取得独立合法更新"
        if inspection is not None:
            stage="INSPECTION"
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

