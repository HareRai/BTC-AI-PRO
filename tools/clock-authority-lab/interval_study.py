"""Conditional research only. Never import into runtime, grant authority or publish."""
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ENDPOINT = "https://open-api.bingx.com/openApi/swap/v2/server/time"
GUARD, PPM, MAX_WIDTH, MAX_AGE = 27, 100, 300, 45000
GAP, WINDOW, CAP = 3500, 95000, 19
PERIODS = {"1m":60000,"5m":300000,"15m":900000,"30m":1800000,
           "1h":3600000,"4h":14400000,"1d":86400000,"1w":604800000}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(x):
    return type(x) is int


def epoch(x):
    return integer(x) and 1500000000000 <= x <= 9999999999999


def mono(x):
    return integer(x) and 0 <= x < 2**63-200000


def drift(delta):
    return (abs(delta)*PPM+999999)//1000000


@dataclass(frozen=True)
class Interval:
    anchor: int
    low: int
    high: int

    def at(self, m):
        require(mono(m) and abs(m-self.anchor)<=MAX_AGE,"reference expired")
        pad=drift(m-self.anchor)
        low,high=self.low+m-self.anchor-pad,self.high+m-self.anchor+pad
        require(high-low<=MAX_WIDTH,"projected uncertainty too wide")
        return low,high


def coordinates(row, origin):
    m0,m1,w0,w1=(row[k] for k in ("m0","m1","w0","w1"))
    require(mono(m0) and mono(m1) and epoch(w0) and epoch(w1),"bad coordinates")
    require(0<=m1-m0<8000 and 0<=w1-w0<8000 and abs((w1-w0)-(m1-m0))<=5,"clock discontinuity/duration")
    om,ow=origin
    require(abs(w0-ow-(m0-om))<=10 and abs(w1-ow-(m1-om))<=10,"wall/mono discontinuity")
    return m0,m1


def unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out,"duplicate JSON key")
        out[k]=v
    return out


def decode(text):
    return json.loads(text,object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))


def reply(row):
    require(row.get("ok") is True and row["status"]==200 and row["url"]==row["finalUrl"]==ENDPOINT and row["tls"],"HTTPS refused")
    headers=row["headers"]
    require(headers.get("age",["0"])==["0"],"cached response")
    require(not any("hit" in h.lower() for h in headers.get("x-cache",[])),"cached response")
    remain=headers.get("x-ratelimit-requests-remain")
    require(remain is None or len(remain)==1 and remain[0].isascii() and remain[0].isdigit() and int(remain[0])>0,"quota refused")
    require("retry-after" not in headers,"retry-after refused")
    body=row["body"]
    require(type(body) is str and len(body.encode("utf-8"))<=8192,"response size")
    data=decode(body)
    require(integer(data["code"]) and data["code"]==0 and epoch(data["data"]["serverTime"]) and data["data"]["serverTime"]==row["server"],"bad timestamp")
    return row["server"]


def group_interval(samples,origin):
    require(len(samples)==5,"no exact five samples")
    anchor=samples[-1]["m1"]
    bound=[]; previous=None; last_t=None; short=0
    for s in samples:
        m0,m1=coordinates(s,origin); t=reply(s)
        short+=int(m1-m0<=300)
        if previous is not None:
            require(GAP<=m0-previous<=10000 and t>last_t,"spacing or server ordering")
        previous,last_t=m1,t
        pad=GUARD+drift(max(abs(anchor-m0),abs(anchor-m1)))
        bound.append((t+anchor-m1-pad,t+anchor-m0+pad))
    require(short>=3,"insufficient short samples")
    lo=max(a for a,b in bound); hi=min(b for a,b in bound)
    wall=origin[1]+anchor-origin[0]
    require(lo<=hi and hi-lo<=MAX_WIDTH and wall-5000<=lo<=hi<=wall+5000,"group conflict/width/offset")
    return Interval(anchor,lo,hi)


def corroborate(interval,row,origin):
    m0,m1=coordinates(row,origin)
    require(m1-m0<=20 and epoch(row.get("network")),"Android network time unavailable")
    lo,_=interval.at(m0); _,hi=interval.at(m1)
    # Reject-only comparison. Never intersects, shrinks, or moves interval.
    require(lo-250<=row["network"]<=hi+250,"Android network time disagrees")
    return (m0,m1,row["network"])


def quota(starts):
    require(all(integer(s) for s in starts),"bad quota ledger")
    for i,m in enumerate(starts):
        if i: require(m-starts[i-1]>=GAP,"quota cadence")
        require(sum(m-WINDOW<x<=m for x in starts[:i+1])<=CAP,"original rolling quota exceeded")


def market_bounds(low,high,event,freshness):
    require(low<=high and event<=low and high-event<=freshness,"whole interval future/stale")


def boundary(period,epoch_ms):
    # Repository uses Monday UTC for weekly bars; other periods use UTC grid.
    offset=345600000 if period=="1w" else 0
    return (epoch_ms-offset)//PERIODS[period]*PERIODS[period]+offset


def closed_boundaries(low,high):
    require(low<=high,"invalid interval")
    result={k:boundary(k,low) for k in PERIODS}
    require(all(boundary(k,high)==v for k,v in result.items()),"closed boundary straddled")
    return result


def funding_boundary(low,high,settlement):
    require((settlement<=low)==(settlement<=high),"funding boundary straddled")


def study(rows):
    require(len(rows)==36,"incomplete raw stream") # six OS, fifteen starts, fifteen results
    first=rows[0]
    origin=(first["m0"],first["w0"])
    starts=[]; intervals=[]; last_os=None; previous=None
    for g in range(3):
        base=g*12
        pre,*body,post=rows[base:base+12]
        require(pre["kind"]==post["kind"]=="network" and pre["group"]==post["group"]==g
                and pre["phase"]=="before" and post["phase"]=="after","group framing")
        samples=[]
        for i in range(5):
            start,row=body[2*i:2*i+2]
            require(start["kind"]=="attempt" and row["kind"]=="https"
                    and row["group"]==g and row["index"]==i and start["attempt"]==row["attempt"]==g*5+i+1
                    and start["m0"]==row["m0"] and start["w0"]==row["w0"],"attempt lineage")
            starts.append(start["m0"]); samples.append(row)
        require(pre["m1"]<=samples[0]["m0"] and samples[-1]["m1"]<=post["m0"]
                and post["m1"]-pre["m0"]<=30000,"group bracket")
        if previous is not None:
            require(pre["m0"]>=previous,"group order")
        previous=post["m1"]
        interval=group_interval(samples,origin)
        for sample in (pre,post):
            a,b,t=corroborate(interval,sample,origin)
            if last_os is not None:
                p,q,u=last_os
                require(a>=q and a-q-20<=t-u<=b-p+20,"Android network clock jump")
            last_os=(a,b,t)
        if intervals:
            lo,hi=intervals[-1].at(interval.anchor)
            require(max(lo,interval.low)<=min(hi,interval.high),"reference renewal conflict")
        intervals.append(interval)
    quota(starts)
    return [{"anchorElapsed":i.anchor,"low":i.low,"high":i.high,"widthMs":i.high-i.low,
             "rawWallRelativeLow":i.low-(origin[1]+i.anchor-origin[0]),
             "rawWallRelativeHigh":i.high-(origin[1]+i.anchor-origin[0])} for i in intervals]


def main(path):
    raw=Path(path).read_text()
    result={"conditional_sample_consistency":False,"utc_authority_established":False,
            "market_admission_attempted":False,"ready":False,"publish":False,
            "assumptions":{"guard_ms":GUARD,"drift_ppm":PPM,"max_age_ms":MAX_AGE}}
    try:
        rows=[decode(line.split("AUTHORITY_RAW ",1)[1]) for line in raw.splitlines() if line.startswith("AUTHORITY_RAW ")]
        result["raw_rows"]=len(rows)
        require("AUTHORITY_ACQUISITION_COMPLETE attempts=15 ready=false publish=false" in raw
                and "AUTHORITY_ACQUISITION_REFUSED" not in raw,"native acquisition refused/incomplete")
        result["groups"]=study(rows)
        result["conditional_sample_consistency"]=True
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        result["refusal"]=str(exc)
    print(json.dumps(result,indent=2))
    return 0 if result["conditional_sample_consistency"] else 1


if __name__=="__main__":
    sys.exit(main(sys.argv[1]))
