"""Nonpublishing dual-endpoint replay adapter, not a runtime gate.

The original packet and exchange payloads are immutable. Only transient local
coordinate views of the same evidence are derived from the independently
validated prior reference hull; raw wall and monotonic pacing/ordering remain
mandatory. The original strict parser runs twice with no strategy or ticket.
This module must never assert current market readiness or UTC authority.
"""
from dataclasses import dataclass
import hashlib,json
from interval_study import require, integer
from projection_study import Point,build_hull


def digest(packet,periods):
    return hashlib.sha256(json.dumps([packet,periods],sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

@dataclass(frozen=True)
class CoordinateView:
    wall:int
    elapsed:int
    lower_utc:int
    upper_utc:int
    hull:object
    def coordinates(self,wall,elapsed):return self.hull.bounds(Point(wall,elapsed))


def raw_points(packet,periods):
    from reference_clock import ORDER,STEPS,packet_span
    wall,elapsed,end,finish=packet_span(packet)
    points=[Point(wall,elapsed),Point(end,finish)]
    frames=packet['frames'];require(type(frames) is list and 0<len(frames)<=4096,'invalid frame count')
    last=(wall,elapsed)
    for f in frames:
        require(type(f) is dict and set(f)=={'wall','elapsed','raw'},'invalid raw frame')
        w,m=f['wall'],f['elapsed'];require(all(integer(x) for x in (w,m)) and last[0]<=w<=end and last[1]<=m<=finish,'raw frame order')
        points.append(Point(w,m));last=(w,m)
    risk=packet['riskInputs'];require(type(risk) is dict and set(risk)=={'contracts','premiumIndex','fundingRate'} and set(periods)==set(STEPS),'complete raw REST evidence')
    pages=[]
    for label in ('1w','1d','4h','1h','30m','15m','5m','1m'):
        if label=='1m':pages.extend((x,risk[x]) for x in ('contracts','premiumIndex','fundingRate'))
        pair=periods[label];require(type(pair) is list and len(pair)==2,'missing dual closed pair');pages.extend((label,p) for p in pair)
    require(tuple(x[0] for x in pages)==ORDER,'original 19-read order')
    prev=None
    for label,p in pages:
        w0,w1,m0,m1=(p[x] for x in ('requested','received','requestedElapsed','receivedElapsed'))
        require(all(integer(x) for x in (w0,w1,m0,m1)) and wall<=w0<=w1<=end and elapsed<=m0<=m1<=finish and
                m1-m0<=10000 and w1-w0<=12000 and abs((w1-w0)-(m1-m0))<=5,'raw read bounds')
        if prev:
            require(w0-prev[0]>=3500 and m0-prev[2]>=3500 and w0>prev[1] and m0>prev[3],'original dual pacing/overlap')
        prev=(w0,w1,m0,m1);points.extend((Point(w0,m0),Point(w1,m1)))
    return sorted(points,key=lambda p:(p.elapsed,p.wall))


def assess(packet,periods,receipts,generation):
    from reference_clock import frame_points,ordered_rest,projected
    from live_replay import check_live_recording
    result={'conditional_both_endpoints_accept':False,'ready':False,'publish':False,'utc_authority_established':False}
    before=None
    try:
        require(packet.get('admissionMode')=='closed-dual-v1','different admission protocol')
        before=digest(packet,periods);points=raw_points(packet,periods);hull=build_hull(points,receipts,generation)
        a=CoordinateView(packet['startWall'],packet['startElapsed'],hull.low,hull.high,hull)
        # Existing conditional clock research's even stricter per-frame
        # causality and whole interval risk/settlement checks remain in force.
        frame_points(packet,a);ordered_rest(packet,periods,a)
        outcomes=[]
        for i in (0,1):
            p,b=projected(packet,periods,a,i)
            o=check_live_recording(p,b,dual=True)
            require(o.get('publish') is False,'publication impossible')
            outcomes.append({k:o.get(k) for k in ('ready','reason','subscriptions','periods','frames','risk_inputs')})
        result['endpoints']=outcomes;require(all(x['ready'] is True for x in outcomes),'original strict endpoint rejected')
        require(all(outcomes[0][k]==outcomes[1][k] for k in ('subscriptions','periods','frames','risk_inputs')),'endpoint disagreement')
        require(before==digest(packet,periods),'original receipt modified')
        result.update(conditional_both_endpoints_accept=True,interval_width_ms=hull.high-hull.low,raw_sha256=before)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError) as e:
        result['reason']=str(e)[:200];result['raw_sha256']=before
    return result


def prefix(packet,receipts,generation):
    from reference_clock import frame_points,packet_span,projected
    from live_replay import check_live_prefix
    out={'prefix_ok':False,'ready':False,'publish':False,'utc_authority_established':False}
    try:
        require(packet.get('admissionMode')=='closed-dual-v1' and packet.get('riskInputs') in (None,{}),'prefix scope')
        w,m,end,finish=packet_span(packet)
        points=[Point(w,m),Point(end,finish)]
        for f in packet['frames']:points.append(Point(f['wall'],f['elapsed']))
        h=build_hull(sorted(points,key=lambda p:(p.elapsed,p.wall)),receipts,generation)
        a=CoordinateView(w,m,h.low,h.high,h);frame_points(packet,a)
        before=digest(packet,None);results=[]
        for i in (0,1):
            p,_=projected(packet,None,a,i);results.append(check_live_prefix(p))
        require(before==digest(packet,None),'raw prefix changed')
        require(all(r.get('ready') is False and r.get('publish') is False for r in results),'unexpected endpoint readiness')
        out['endpoint_reasons']=[r.get('reason') for r in results]
        if all(r.get('prefix_ok') is True for r in results):out['prefix_ok']=True
        else:out['pending']=all(r.get('prefix_ok') is True or r.get('reason') in ('初始连接心跳缺失或超时','逐笔成交通道订阅未确认') for r in results)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError) as e:out['reason']=str(e)[:160]
    return out
