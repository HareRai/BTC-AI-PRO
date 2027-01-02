"""Offline NTS renewal schedule and conditional interval experiment.

Separate from trading runtime. Five predetermined 16s-or-longer samples;
chain continuity, preserve 45s per-anchor lifetime, use only currently
valid intervals. Earlier stale samples are not used for narrowing. This
is research, not a production time authority or an authorization criterion.
"""
from dataclasses import dataclass
from interval_study import MAX_WIDTH, MAX_AGE, require, integer, drift

MIN_GAP=16000 # RFC 5905 MINPOLL. No polling faster to seek a favorable sample.


@dataclass(frozen=True)
class Snapshot:
    generation:str
    uid:str
    start:int
    anchor:int
    low:int
    high:int

    def project(self,at):
        require(0<=at-self.anchor<=MAX_AGE,'expired or future anchor')
        delta=at-self.anchor;pad=drift(delta)
        lo,hi=self.low+delta-pad,self.high+delta+pad
        require(lo<=hi and hi-lo<=MAX_WIDTH,'projected interval too wide')
        return lo,hi


def study(samples,generation,expected_count=5):
    require(expected_count in (5,9) and type(samples) is list and len(samples)==expected_count and bool(generation),'exact scheduled sample count required')
    uid=set();prior=None;results=[];accepted=[]
    for s in samples:
        require(s.generation==generation and bool(s.uid) and s.uid not in uid,'generation or duplicate receipt')
        uid.add(s.uid)
        require(all(integer(x) for x in (s.start,s.anchor,s.low,s.high)) and 0<=s.start<s.anchor<=s.start+300 and s.low<=s.high,'sample coordinates/status')
        if prior is not None:
            require(s.start-prior.start>=MIN_GAP,'poll interval below minimum')
            # Reject a missing renewal instead of interpolating across gap.
            require(s.anchor-prior.anchor<=MAX_AGE,'renewal gap')
        # Reconcile with all still-fresh preceding independently authenticated
        # observations, but never include expired data or intersect time across
        # session change. Correlated server error remains an unproven assumption.
        accepted=[a for a in accepted if s.anchor-a.anchor<=MAX_AGE]
        bounds=[a.project(s.anchor) for a in accepted]+[s.project(s.anchor)]
        low=max(a for a,b in bounds);high=min(b for a,b in bounds)
        require(low<=high,'fresh samples conflict')
        results.append({'anchor':s.anchor,'low':low,'high':high,'fresh_samples':len(bounds),'width_ms':high-low})
        accepted.append(s);prior=s
    require(results[-1]['fresh_samples']>=3,'insufficient contemporaneous samples')
    return {'conditional_series_consistent':True,'series':results,'utc_authority_established':False,'ready':False,'publish':False}
