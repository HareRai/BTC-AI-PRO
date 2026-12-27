"""Experimental read-only proof of a previously disputed 1m candle.

Not an app feature or strategy admission. The sole prior input is the
affected time coordinate and a conservative previous-session close bound.
All market values and gate results come from an independent new recording.
"""
import json
from app.market import STEPS
import live_core as core
from live_replay import check_live_recording

QUIET=300000
STEP=STEPS["1m"]

def recover_affected(packet,periods,*,affected_open,prior_receipt,prior_closed_upper_bound):
    def fail(reason):
        return dict(ready=False,reason=reason,publish=False)
    # Even if the prior session id is reused by a new native object, wall time
    # and full original independent replay prevent mixing old payloads.
    if any(type(x) is not int for x in (affected_open,prior_receipt,prior_closed_upper_bound)):
        return fail("invalid prior time coordinate")
    if (affected_open<1500000000000 or affected_open%STEP or
        not affected_open<=prior_receipt<affected_open+STEP or
        not prior_receipt<=prior_closed_upper_bound<=prior_receipt+95000):
        return fail("invalid prior time bounds")
    start=packet.get("startWall") if isinstance(packet,dict) else None
    if type(start) is not int or start<prior_closed_upper_bound+QUIET or start<affected_open+STEP:
        return fail("prior session close/quiet period not established")
    def inspection(ob,sid,risks,clock):
        end=clock[0]
        matches=[]
        for record in ob.records["1m"]:
            row=json.loads(record[1])
            if row["time"]==affected_open:
                if record[0]!="confirmed":raise ValueError("not confirmed")
                matches.append(row)
        forming=ob.forming.get("1m",{})
        if (len(matches)!=1 or matches[0]["end"]!=affected_open+STEP
            or matches[0]["requested"]<start or matches[0]["closed"] is not True):
            raise ValueError("affected candle absent or unconfirmed")
        if (forming.get("time")!=core.boundary("1m",end) or forming["time"]<=affected_open
            or not start<=forming.get("updated",0)<=end or forming.get("source")!="BingX WS"
            or forming.get("closed") is not False):
            raise ValueError("fresh current successor missing")
        return dict(affected_open=affected_open,confirmed_end=matches[0]["end"],
            fresh_successor_open=forming["time"],new_ws_update=forming["updated"],
            both_independent_rest=True)
    result=check_live_recording(packet,periods,inspection=inspection)
    if result.get("ready") is True and result.get("inspection",{}).get("both_independent_rest") is not True:
        return fail("no independent recovery inspection")
    return result


def verify_targeted_recovery(raw,*,affected_open,prior_receipt,prior_closed_upper_bound):
    """Strict original 1m replay and independent paired REST, never full-ready."""
    from live_observation import Observation
    from closed_feed import confirmed_period
    from types import SimpleNamespace
    from app.market import SYMBOL

    def fail(reason):
        return dict(targeted_closed_recovery=False,full_ready=False,publish=False,reason=reason)
    old_now,old_time=core.now,core.time
    try:
        if any(type(x) is not int for x in (affected_open,prior_receipt,prior_closed_upper_bound)):
            return fail("prior coordinate type")
        if (affected_open<1500000000000 or affected_open%STEP or
            not affected_open<=prior_receipt<affected_open+STEP or
            not prior_receipt<=prior_closed_upper_bound<=prior_receipt+95000):
            return fail("prior coordinate bounds")
        start,start_elapsed,end,elapsed=(raw[k] for k in ("opened_wall","opened_elapsed","end","elapsed"))
        if any(type(x) is not int for x in (start,start_elapsed,end,elapsed)):
            return fail("clock type")
        if (start<max(affected_open+STEP,prior_closed_upper_bound+QUIET) or start_elapsed<0
            or not 0<=end-start<20000 or not 0<=elapsed-start_elapsed<20000
            or abs((end-start)-(elapsed-start_elapsed))>500):
            return fail("clock bounds or quiet")
        frames,pair=raw["frames"],raw["pairs"]
        if not isinstance(frames,list) or not 0<len(frames)<=4096 or not isinstance(pair,list) or len(pair)!=2:
            return fail("recording or pair count")
        topic=SYMBOL+"@kline_1m"
        clock=[start]
        core.now=lambda:clock[0];core.time=SimpleNamespace(time=lambda:clock[0]/1000)
        o=Observation();sid=o.opened(lambda _:None)
        size=0;previous_wall,previous_elapsed=start,start_elapsed;ack_at=None
        for frame in frames:
            wall,offset,msg=(frame[k] for k in ("wall","elapsed","raw"))
            if (type(wall) is not int or type(offset) is not int or not isinstance(msg,str)
                or len(msg)>1048576 or not previous_wall<=wall<=end or not previous_elapsed<=offset<=elapsed
                or abs((wall-start)-(offset-start_elapsed))>500):
                return fail("raw frame bounds")
            n=len(msg.encode("utf-8",errors="strict"));size+=n
            if n>1048576 or size>8*1024*1024:return fail("raw byte bounds")
            # This is exactly one public period, not a nine-channel admission.
            if msg!="Ping":
                obj=json.loads(msg)
                if (not isinstance(obj,dict) or
                    (obj.get("id")!=topic if obj.get("id") is not None and not obj.get("data")
                     else obj.get("dataType")!=topic)):
                    return fail("unexpected topic")
            clock[0]=wall
            if not o.feed(sid,msg):return fail(o.last_failure or "raw replay rejected")
            if ack_at is None and topic in o.acks:ack_at=wall
            previous_wall,previous_elapsed=wall,offset
        clock[0]=end
        if ack_at is None or o.acks!={topic} or not o.last_ping or not 0<=end-o.last_ping<=25000:
            return fail("subscription/heartbeat")
        if (any(type(p["requested"]) is not int or p["requested"]<max(ack_at,affected_open+STEP)
                for p in pair) or pair[1]["requested"]-pair[0]["requested"]<3500):
            return fail("independent pair timing")
        records=confirmed_period("1m",pair,end)
        target=[json.loads(record[1]) for record in records if json.loads(record[1])["time"]==affected_open]
        f=o.forming.get("1m",{})
        if (len(target)!=1 or target[0]["closed"] is not True or target[0]["end"]!=affected_open+STEP
            or f.get("time")!=core.boundary("1m",end) or f["time"]<=affected_open
            or f.get("closed") is not False or f.get("source")!="BingX WS"
            or not start<=f.get("updated",0)<=end or end-f["updated"]>30000):
            return fail("affected candle or current successor missing")
        return dict(targeted_closed_recovery=True,full_ready=False,publish=False,
            confirmed_rows=len(records),affected_open=affected_open,affected_end=target[0]["end"],
            successor_open=f["time"],successor_received=f["updated"],cutoff=end)
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError,AttributeError):
        return fail("malformed or unconfirmed evidence")
    finally:core.now,core.time=old_now,old_time
