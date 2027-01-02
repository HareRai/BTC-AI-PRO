"""Nonpublishing conservative projection design for immutable capture inputs.

No runtime activation. Caller must establish genuine trusted receipt lineage;
these dataclasses are only conditional test structures. No future reference
may retroactively certify a raw event. A fixed conservative origin hull is
constructed from the event's own prior valid anchors, never shrinking via
future samples. This preserves original elapsed durations between derived
endpoint views and separately demands raw wall/monotonic ordering. Original
market parsers/risk must still run for both endpoint views in a later stage.
"""
from dataclasses import dataclass
from interval_study import MAX_AGE, MAX_WIDTH, require, integer, epoch, mono, drift, market_bounds, closed_boundaries, funding_boundary

@dataclass(frozen=True)
class Receipt:
    generation:str
    uid:str
    elapsed:int
    wall:int
    low:int
    high:int
    delivered:int|None=None
    delivered_wall:int|None=None
    def available(self,p):
        return (self.elapsed<=p.elapsed if self.delivered is None else self.delivered<p.elapsed) and (self.wall if self.delivered_wall is None else self.delivered_wall)<=p.wall
    def at(self,m):
        require(0<=m-self.elapsed<=MAX_AGE,'no future reference or expired anchor')
        d=m-self.elapsed;p=drift(d)
        l,h=self.low+d-p,self.high+d+p
        require(l<=h and h-l<=MAX_WIDTH,'projected width')
        return l,h

@dataclass(frozen=True)
class Point:
    wall:int
    elapsed:int

@dataclass(frozen=True)
class Hull:
    start_elapsed:int
    low:int
    high:int
    points:frozenset
    def bounds(self,p):
        require(p in self.points,'point not validated')
        d=p.elapsed-self.start_elapsed
        return self.low+d,self.high+d


def build_hull(points,receipts,generation):
    require(type(points) is list and bool(points) and len(points)<=8192 and type(receipts) is list and 3<=len(receipts)<=64 and bool(generation),'missing bounded input')
    # Input points in raw chronological order; equality allowed for multiple
    # frames on same clock tick, but no time reversal or fabricated adjustment.
    start=points[0];last=None
    for p in points:
        require(epoch(p.wall) and mono(p.elapsed) and abs((p.wall-start.wall)-(p.elapsed-start.elapsed))<=10,'raw clock discontinuity')
        if last:require(p.wall>=last.wall and p.elapsed>=last.elapsed,'raw point order')
        last=p
    require(0<=last.elapsed-start.elapsed<95000,'original capture budget')
    # Exactly one generation; monotone fresh evidence and per-receipt clock
    # continuity. Do not derive trust from market payload values.
    seen=set();previous=None
    for r in receipts:
        require(r.generation==generation and bool(r.uid) and r.uid not in seen,'reference generation/replay')
        seen.add(r.uid)
        require(epoch(r.wall) and epoch(r.low) and epoch(r.high) and mono(r.elapsed) and r.low<=r.high and r.high-r.low<=MAX_WIDTH,'bad receipt')
        require(r.wall-5000<=r.low<=r.high<=r.wall+5000 and abs((r.wall-start.wall)-(r.elapsed-start.elapsed))<=10,'raw/independent clock conflict')
        require((r.delivered is None)==(r.delivered_wall is None),'partial delivery stamp')
        if r.delivered is not None:
            require(mono(r.delivered) and epoch(r.delivered_wall) and 0<=r.delivered-r.elapsed<=2000 and abs((r.delivered_wall-r.wall)-(r.delivered-r.elapsed))<=10,'invalid delivery stamp')
        if previous:
            require(0<r.elapsed-previous.elapsed<=MAX_AGE,'reference sequence/renewal gap')
            a,b=previous.at(r.elapsed);require(max(a,r.low)<=min(b,r.high),'renewal contradiction')
        previous=r
    # Three overlapping samples are required at each activation/renewal
    # anchor. At 16s minimum polling, requiring three prior <=45s receipts
    # at EVERY instant would leave a 3s gap each cycle (48>45). A verified
    # newest sample's *own wider* prior interval, not a stale group
    # intersection, is the active bound. Other samples only corroborate, so
    # their later expiry never silently preserves their narrowing effect.
    certified=[]
    for i,r in enumerate(receipts):
        available=[q for q in receipts[:i+1] if 0<=r.elapsed-q.elapsed<=MAX_AGE]
        if len(available)<3:
            require(not certified,'renewal lost corroboration')
            continue
        intervals=[q.at(r.elapsed) for q in available]
        require(max(x for x,y in intervals)<=min(y for x,y in intervals),'contemporary reference conflict')
        certified.append(r)
    lo=[];hi=[]
    for p in points:
        available=[r for r in certified if 0<=p.elapsed-r.elapsed<=MAX_AGE and r.available(p)]
        require(bool(available),'no fresh certified anchor')
        a,b=available[-1].at(p.elapsed)
        # Hull union, not intersection across events. Map earliest and latest
        # plausible UTC to same origin, then choose broadest enclosing interval.
        d=p.elapsed-start.elapsed;lo.append(a-d);hi.append(b-d)
    lower,upper=min(lo),max(hi)
    require(lower<=upper and upper-lower<=MAX_WIDTH,'capture hull too wide')
    return Hull(start.elapsed,lower,upper,frozenset(points))


def validate_event(hull,p,event,max_age):
    market_bounds(*hull.bounds(p),event,max_age)


def validate_grid(hull,p):
    return closed_boundaries(*hull.bounds(p))


def validate_settlement(hull,p,settlement):
    funding_boundary(*hull.bounds(p),settlement)
