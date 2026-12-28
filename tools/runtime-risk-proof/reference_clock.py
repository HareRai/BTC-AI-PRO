"""Isolated conditional time-reference replay (no network or live publication).

Never overwrite received market data. A transient coordinate view is used only
to run the existing strict parser twice over identical exchange payloads.
Both bounds, explicit causality, complete raw coordinate ledger and corroboration
are mandatory. A provisional prefix may permit public reads; only complete
pre/post evidence supports a historical conditional diagnostic. Clock endpoint
semantics and drift are explicit assumptions, not guaranteed UTC accuracy.
"""
from copy import deepcopy
import json
from dataclasses import dataclass
from app.archive import boundary
from app.market import STEPS
from live_replay import check_live_prefix, check_live_recording
from live_core import TTL

ORDER = ("1w","1w","1d","1d","4h","4h","1h","1h","30m","30m","15m","15m","5m","5m",
         "contracts","premiumIndex","fundingRate","1m","1m")
MIN_EPOCH, MAX_EPOCH = 1500000000000, 9999999999999
MAX_DRIFT_PPM = 100    # experimental assumption; not an exchange/device guarantee
GUARD = 27             # network-timestamp quantization/experimental margin
GROUP, GAP, CAPTURE = 30000, 3500, 95000

class Refusal(ValueError):
    pass

def must(condition, reason):
    if not condition:
        raise Refusal(reason)

def integer(x):
    return type(x) is int

def epoch(x):
    return integer(x) and MIN_EPOCH <= x <= MAX_EPOCH

def mono(x):
    return integer(x) and 0 <= x < 2**63-200000

def drift(delta):
    return (abs(delta)*MAX_DRIFT_PPM+999999)//1000000

@dataclass(frozen=True)
class Anchor:
    wall: int
    elapsed: int
    duration: int
    lower_utc: int
    upper_utc: int
    scope: str

    def coordinates(self, wall, elapsed):
        must(epoch(wall) and mono(elapsed), "invalid raw coordinate")
        delta = elapsed-self.elapsed
        must(0 <= delta <= self.duration and abs(wall-self.wall-delta)<=10, "raw clock discontinuity")
        return self.lower_utc+delta, self.upper_utc+delta

def packet_span(packet):
    if type(packet) is not dict:
        raise Refusal("bad packet")
    a,m,b,n=(packet[k] for k in ("startWall","startElapsed","wall","elapsed"))
    must(epoch(a) and epoch(b) and mono(m) and mono(n)
         and 0<=n-m<CAPTURE and 0<=b-a<CAPTURE and abs((b-a)-(n-m))<=10
         and integer(packet.get("session")) and packet["session"]>0, "raw capture discontinuity")
    return a,m,b,n

def validate_group(samples, anchor, capture_end, start_wall, *, post):
    must(type(samples) is list and 3<=len(samples)<=5, "missing sample group")
    previous=None; short=[]; wall_last=None
    for s in samples:
        must(type(s) is dict and set(s)=={"send","receive","monoSend","monoReceive","server"}, "bad sample")
        a,b,m,n,t=(s[k] for k in ("send","receive","monoSend","monoReceive","server"))
        must(epoch(a) and epoch(b) and epoch(t) and mono(m) and mono(n)
             and 0<=n-m<=8000 and 0<=b-a<=8000 and abs((b-a)-(n-m))<=5
             and abs(a-start_wall-(m-anchor))<=10 and abs(b-start_wall-(n-anchor))<=10, "invalid sample clock")
        must((capture_end+GAP<=m<=n<=capture_end+GROUP) if post else
             (anchor-GROUP<=m<=n<=anchor-GAP), "sample outside bracket")
        if previous is not None:
            must(GAP<=m-previous<=10000 and 0<=a-wall_last<=10000
                 and abs((a-wall_last)-(m-previous))<=5,"sample spacing")
        previous,wall_last=n,b
        if n-m<=300:
            pad=GUARD+drift(max(abs(anchor-m),abs(anchor-n)))
            short.append((t+anchor-n-pad,t+anchor-m+pad))
    must(len(short)>=3, "insufficient short samples")
    lo=max(x[0] for x in short); hi=min(x[1] for x in short)
    must(lo<=hi and hi-lo<=300 and lo>=start_wall-5000 and hi<=start_wall+5000, "group conflict or wide bounds")
    return lo,hi

def corroborate(network, a,m,n,lo,hi, *, full):
    # Android's network time is not an authenticated authority; it is used
    # ONLY to reject disagreement/quasi-jumps, never to narrow or expand bounds.
    must(type(network) is list and len(network)==(2 if full else 1), "no independent corroboration")
    previous=None
    for i,s in enumerate(network):
        must(type(s) is dict and set(s)=={"wall","elapsed","network"}, "bad corroboration")
        w,t,u=(s[k] for k in ("wall","elapsed","network"))
        must(epoch(w) and epoch(u) and mono(t) and abs(w-a-(t-m))<=10, "corroboration raw clock")
        must((m-GROUP<=t<=m) if i==0 else (n<=t<=n+GROUP), "corroboration not contemporaneous")
        # Margin for corroborating comparison only, NOT a market skew tolerance.
        must(lo+(t-m)-250<=u<=hi+(t-m)+250, "independent clock disagrees")
        if previous:
            must(abs((u-previous[0])-(t-previous[1]))<=20, "independent clock changed")
        previous=(u,t)

def anchor_for(packet, evidence, *, full):
    a,m,b,n=packet_span(packet)
    must(type(evidence) is dict and set(evidence)=={"pre","post","network","session","attempts"}, "unexpected clock evidence")
    must(integer(evidence["session"]) and evidence["session"]==packet["session"] and integer(evidence["attempts"]) and evidence["attempts"]==(19 if full else 0),"clock proof session or market attempt mismatch")
    lo,hi=validate_group(evidence["pre"],m,n,a,post=False)
    if full:
        l2,h2=validate_group(evidence["post"],m,n,a,post=True)
        lo,hi=max(lo,l2),min(hi,h2)
        must(lo<=hi, "pre/post conflict")
    else:
        must(evidence["post"]==[] and n-m<=31000, "provisional scope exceeded")
    corroborate(evidence["network"],a,m,n,lo,hi,full=full)
    # Enclose every evaluation instant, including drift across this actual
    # session; monotonic intervals remain exact in both transient views.
    pad=drift(n-m)
    lo-=pad;hi+=pad
    must(hi-lo<=300 and lo>=a-5000 and hi<=a+5000, "capture uncertainty too wide")
    return Anchor(a,m,n-m,lo,hi,"conditional historical" if full else "provisional collection")

def frame_points(packet,anchor):
    frames=packet.get("frames")
    must(type(frames) is list and 0<len(frames)<=4096,"frame count")
    last_wall,last_mono=anchor.wall,anchor.elapsed
    size=0
    for f in frames:
        must(type(f) is dict and set(f)=={"wall","elapsed","raw"} and type(f["raw"]) is str,"frame shape")
        wall,m=f["wall"],f["elapsed"]; q=anchor.coordinates(wall,m)
        must(wall>=last_wall and m>=last_mono,"frame order")
        last_wall,last_mono=wall,m
        size+=len(f["raw"].encode("utf-8",errors="strict"))
        must(len(f["raw"].encode("utf-8",errors="strict"))<=1048576 and size<=8*1024*1024,"frame size")
        raw=f["raw"]
        if raw=="Ping":continue
        msg=json.loads(raw)
        must(type(msg) is dict,"frame structure")
        topic=msg.get("dataType")
        # Existing parser still handles all schema, ACK, price, volume and
        # duplicate checks. Explicit timing adds strict event causality.
        if topic=="BTC-USDT@trade":
            must(type(msg.get("data")) is list and bool(msg["data"]),"trade rows")
            for row in msg["data"]:
                t=row.get("T") if type(row) is dict else None
                must(epoch(t) and t<=q[0] and q[1]-t<=30000,"trade future or stale at receipt")
        elif isinstance(topic,str) and topic.startswith("BTC-USDT@kline_"):
            period=topic.removeprefix("BTC-USDT@kline_")
            must(period in STEPS and type(msg.get("data")) is list and bool(msg["data"]),"candle rows")
            for row in msg["data"]:
                t=row.get("T") if type(row) is dict else None
                must(epoch(t) and t<=q[0] and t==boundary(period,t),"candle future or off-grid at receipt")
                must((t+STEPS[period]<=q[0])==(t+STEPS[period]<=q[1]),"forming/closed ambiguous")

def ordered_rest(packet,periods,anchor):
    inputs=packet.get("riskInputs")
    must(type(inputs) is dict and set(inputs)=={"contracts","premiumIndex","fundingRate"}
         and type(periods) is dict and set(periods)==set(STEPS),"missing market REST")
    pages=[]
    for period in ("1w","1d","4h","1h","30m","15m","5m","1m"):
        if period=="1m":pages.extend((x,inputs[x]) for x in ("contracts","premiumIndex","fundingRate"))
        pair=periods[period]
        must(type(pair) is list and len(pair)==2,"missing REST pair")
        pages.extend((period,v) for v in pair)
    must(tuple(x[0] for x in pages)==ORDER,"REST order")
    previous=None; end=anchor.coordinates(packet["wall"],packet["elapsed"])
    for label,v in pages:
        a,b,m,n=(v[k] for k in ("requested","received","requestedElapsed","receivedElapsed"))
        q0=anchor.coordinates(a,m);q1=anchor.coordinates(b,n)
        must(0<=n-m<=12000 and 0<=b-a<=12000 and abs((b-a)-(n-m))<=5,"REST duration")
        if previous:
            must(m-previous[0]>=GAP and m>previous[1] and a>previous[2],"REST overlap or cadence")
        previous=m,n,b
        if label in STEPS:
            wanted=v.get("end")
            must(all(boundary(label,x)==wanted for x in (*q0,*q1,*end)), "ambiguous closed boundary")
        elif label=="fundingRate":
            must(type(v["raw"]["data"]) is list,"funding format")
            for row in v["raw"]["data"]:
                t=row.get("fundingTime")
                must(epoch(t) and t<=q1[0],"future settled funding")
        elif label=="premiumIndex":
            row=v["raw"]["data"]
            t=row.get("time")
            if t is not None:
                must(epoch(t) and t<=q1[0] and end[1]-t<=TTL[label],"mark future/stale")
            next_=row.get("nextFundingTime")
            must(epoch(next_) and next_>end[1],"next funding ambiguous")
            # updateTime is not silently treated as a mark-time guarantee.
        else:
            must(end[1]-q1[0]<=3600000,"contract stale")
    return pages

def projected(packet,periods,anchor,index):
    """Transient local-coordinate view; absolutely no exchange raw values altered."""
    p=deepcopy(packet); bars=deepcopy(periods) if periods is not None else None
    p["startWall"]=(anchor.lower_utc,anchor.upper_utc)[index]
    p["wall"]=anchor.coordinates(packet["wall"],packet["elapsed"])[index]
    for f,orig in zip(p["frames"],packet["frames"]):
        f["wall"]=anchor.coordinates(orig["wall"],orig["elapsed"])[index]
    if bars is not None:
        raw_pages=list(packet["riskInputs"].values())+[v for period in periods.values() for v in period]
        out_pages=list(p["riskInputs"].values())+[v for period in bars.values() for v in period]
        for v,orig in zip(out_pages,raw_pages):
            for wall,elapsed in (("requested","requestedElapsed"),("received","receivedElapsed")):
                v[wall]=anchor.coordinates(orig[wall],orig[elapsed])[index]
    return p,bars

def assess(packet,periods,evidence,*,full):
    result={"conditional_historical":False,"collection_allowed":False,"ready":False,"publish":False}
    try:
        anchor=anchor_for(packet,evidence,full=full)
        frame_points(packet,anchor)
        if full:ordered_rest(packet,periods,anchor)
        else:must(packet.get("riskInputs") in ({},None) and periods is None,"provisional contains REST")
        outcomes=[]
        for i in (0,1):
            p,r=projected(packet,periods,anchor,i)
            o=check_live_recording(p,r) if full else check_live_prefix(p)
            must(o.get("publish") is False and ((o.get("ready") is True) if full else
                (o.get("prefix_ok") is True and o.get("ready") is False)),"original bounded replay refused")
            outcomes.append(o)
        if full:
            # Both original gates must agree on complete counts. No strategy
            # profile/inspection, no ticket, no current ready flag.
            must(all(outcomes[0].get(k)==outcomes[1].get(k) for k in ("subscriptions","periods","frames","risk_inputs")),"replay disagreement")
            result["conditional_historical"]=True
        else:result["collection_allowed"]=True
        result.update(reason="conditional reference evidence only; original live publication remains disabled",
                      offset_interval=[anchor.lower_utc-anchor.wall,anchor.upper_utc-anchor.wall])
    except (Refusal,TypeError,ValueError,KeyError,IndexError,AttributeError,UnicodeError,OverflowError,ArithmeticError) as exc:
        result["reason"]=str(exc) if isinstance(exc,Refusal) else "malformed evidence or market input"
    return result

# Separate REST-only historical observation. The strict reference replay above
# is never relaxed, and no WS price, volume or inferred timestamp enters this
# observation. Clock-uncertain WS values are not repaired, replayed or used.
def historical_ws_exclusion(packet, anchor):
    from app.archive import candle
    from app.market import SYMBOL, number
    from live_core import TOPICS, TOPIC

    frames=packet.get("frames")
    must(type(frames) is list and 0<len(frames)<=4096,"invalid frame count")
    last_wall,last_mono=anchor.wall,anchor.elapsed
    acks=set(); last_ping=anchor.elapsed; ack_at=None
    size=0; uncertain=0; rows_seen=0
    for f in frames:
        must(type(f) is dict and set(f)=={"wall","elapsed","raw"} and type(f["raw"]) is str,"bad frame envelope")
        wall,m,raw=f["wall"],f["elapsed"],f["raw"]
        q=anchor.coordinates(wall,m)
        must(wall>=last_wall and m>=last_mono,"frame order")
        last_wall,last_mono=wall,m
        n=len(raw.encode("utf-8",errors="strict"));size+=n
        must(n<=1048576 and size<=8*1024*1024,"frame size")
        must(len(acks)==len(TOPICS) or m-anchor.elapsed<=20000,"ack deadline")
        must(m-last_ping<=25000,"heartbeat deadline")
        if raw=="Ping":
            last_ping=m
            continue
        msg=json.loads(raw)
        must(type(msg) is dict and type(msg.get("code")) is int and msg["code"]==0,"bad WS response")
        key=msg.get("id")
        if key is not None and not msg.get("data"):
            must(key in TOPICS and key not in acks,"invalid ack")
            acks.add(key)
            if len(acks)==len(TOPICS):ack_at=m
            continue
        topic=msg.get("dataType")
        must(topic in acks and topic in TOPICS and type(msg.get("data")) is list and bool(msg["data"]),"unacknowledged or invalid topic")
        for row in msg["data"]:
            must(type(row) is dict and epoch(row.get("T")),"invalid event timestamp")
            t=row["T"]
            must(t<=q[1],"definitely future WS event")
            rows_seen+=1
            if topic==TOPIC:
                must(row.get("s")==SYMBOL and str(row.get("t")).isdigit(),"trade identity")
                number(row["p"]);number(row["q"])
                must(q[1]-t<=30000,"stale trade")
                uncertain+=int(t>q[0])
            else:
                period=topic.removeprefix(SYMBOL+"@kline_")
                must(msg.get("s")==SYMBOL and period in STEPS and boundary(period,t)==t,"candle identity")
                # Validate the raw values only. This upper-coordinate check does
                # not confirm a forming/closed row, and its result is discarded.
                candle(period,dict(time=t,open=row["o"],high=row["h"],low=row["l"],
                    close=row["c"],volume=row["v"]),q[1],"BingX WS")
                uncertain+=int(t>q[0] or ((t+STEPS[period]<=q[0])!=(t+STEPS[period]<=q[1])))
    must(ack_at is not None and anchor.elapsed+anchor.duration-last_ping<=25000,"incomplete WS identity or heartbeat")
    must(rows_seen>0 and uncertain>0,"no uncertain WS events to exclude")
    return ack_at,rows_seen,uncertain


def assess_closed_only(packet, periods, evidence):
    from closed_feed import analyze, confirmed_period
    result={"closed_only":False,"ready":False,"publish":False}
    try:
        anchor=anchor_for(packet,evidence,full=True)
        ack_at,seen,uncertain=historical_ws_exclusion(packet,anchor)
        pages=ordered_rest(packet,periods,anchor)
        must(all(v["requestedElapsed"]>=ack_at for _,v in pages),"REST before subscription identity")
        outputs=[]
        for i in (0,1):
            p,r=projected(packet,periods,anchor,i)
            # Each pair must independently pass the original archive validator
            # at BOTH reference bounds, including equal rows and latest close.
            for period in STEPS:
                must(bool(confirmed_period(period,r[period],p["wall"])),"unconfirmed closed period")
            view=analyze({"at":p["wall"],"periods":r})
            must(view["source"]=="BingX REST" and view["publish"] is False and view["strategy"]=="未开放"
                and set(view["periods"])==set(STEPS) and all(v["ready"] is True for v in view["periods"].values()),
                "incomplete closed analysis")
            outputs.append(view)
        must(outputs[0]["periods"]==outputs[1]["periods"] and outputs[0]["expires"]==outputs[1]["expires"],"historical results differ across clock bounds")
        result.update(closed_only=True, reason="independent closed REST observation only",
            offset_interval=[anchor.lower_utc-anchor.wall,anchor.upper_utc-anchor.wall],
            as_of_interval=list(anchor.coordinates(packet["wall"],packet["elapsed"])),
            periods=outputs[0]["periods"], ws_rows_excluded=seen, ws_uncertain=uncertain)
    except (Refusal,TypeError,ValueError,KeyError,IndexError,AttributeError,UnicodeError,OverflowError,ArithmeticError):
        result["reason"]="independent closed REST evidence incomplete or contradictory"
    return result
