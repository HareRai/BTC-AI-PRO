"""Nonpublishing design: a single immutable conservative UTC-origin envelope
per rolling worker session. This is a feasibility study, not live admission.

Why: shifting endpoint offsets between packets can retroactively change
worker state, reverse adjacent frames, or shrink an exactly 3500ms pacing
gap. Original parser uses a stable startWall/startElapsed identity. A fixed
origin interval encloses each *subsequent* independently certified prior
bound, never adjusts a prior timestamp, and preserves elapsed durations
exactly. It must revoke if any actual prior bound escapes the fixed envelope.
No guarantee for 120 minutes; no drift assumption beyond existing explicit
reference model, no new strategy or automatic retry.
"""
from dataclasses import dataclass
from interval_study import require,integer,epoch,mono,MAX_WIDTH
from projection_study import Point,Receipt,build_hull
from reference_clock import frame_points,ordered_rest,projected

@dataclass(frozen=True)
class FixedEnvelope:
    generation:str
    session:int
    origin:Point
    low:int
    high:int
    @classmethod
    def open(cls,generation,session,origin,receipts):
        require(type(generation) is str and bool(generation) and integer(session) and session>0,'native session identity')
        # Only prior independently certified receipt at the actual opening;
        # not a fitted interval based on market price or later samples.
        h=build_hull([origin],receipts,generation)
        width=h.high-h.low;require(0<=width<=MAX_WIDTH,'reference width')
        # Deterministic broadening to the existing cap, never tighter.
        # This only makes old freshness/causality gates stricter.
        margin=MAX_WIDTH-width
        low=h.low-margin//2;high=h.high+(margin-margin//2)
        require(epoch(low) and epoch(high) and low>=origin.wall-5000 and high<=origin.wall+5000,'fixed offset range')
        return cls(generation,session,origin,low,high)
    @property
    def wall(self):return self.origin.wall
    @property
    def elapsed(self):return self.origin.elapsed
    @property
    def lower_utc(self):return self.low
    @property
    def upper_utc(self):return self.high
    def at(self,p):
        require(type(p) is Point and epoch(p.wall) and mono(p.elapsed) and p.elapsed>=self.origin.elapsed and p.wall>=self.origin.wall and
                abs((p.wall-self.origin.wall)-(p.elapsed-self.origin.elapsed))<=500,'original raw session clock')
        d=p.elapsed-self.origin.elapsed
        return self.low+d,self.high+d
    def verify(self,session,points,receipts):
        require(session==self.session and bool(points),'different native session')
        # Existing bounded prior projection validates each point, its own
        # anchor availability, and raw continuity. No later sample can tighten.
        h=build_hull(points,receipts,self.generation)
        shift=points[0].elapsed-self.origin.elapsed
        # The union must be a subset of the immutable envelope.
        require(self.low+shift<=h.low<=h.high<=self.high+shift,'fixed reference escaped; revoke')
        for p in points:self.at(p)
        return True
    def coordinates(self,wall,elapsed):
        # For old parser adapter only; call verify on exact points first!
        return self.at(Point(wall,elapsed))

def conservative_transforms(e,packet,periods,points,receipts):
    """Endpoint views for initial full capture only. No current ready flag.
    Caller must validate raw ordering, budgets and pacing *before* this.
    Later rolling deltas need their own raw ledger checks, same fixed identity,
    no use of this initial packet routine as a runtime handoff.
    """
    require(e.verify(packet['session'],points,receipts),'fixed reference proof')
    require(packet['startWall']==e.origin.wall and packet['startElapsed']==e.origin.elapsed,'raw capture start mismatch')
    class View:
        wall=e.origin.wall;elapsed=e.origin.elapsed
        lower_utc=e.low;upper_utc=e.high
        def coordinates(self,wall,elapsed):return e.coordinates(wall,elapsed)
    ref=View()
    frame_points(packet,ref);ordered_rest(packet,periods,ref)
    return [projected(packet,periods,ref,i) for i in (0,1)]
