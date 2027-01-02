"""Exact strict-120 coverage arithmetic for a *separate* combined recovery study.
No live data fabrication or changes to original market/clock/runtime guards.
The original two-epoch wire-only acceptance remains unchanged.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Point:
    wall: int
    elapsed: int

@dataclass(frozen=True)
class Outage:
    kind: str
    end: Point
    fresh: Point


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def delta(a, b):
    require(type(a.wall) is int and type(a.elapsed) is int and type(b.wall) is int and type(b.elapsed) is int,
            'exact observed point types')
    d=b.elapsed-a.elapsed
    require(d>=0 and b.wall>=a.wall and abs((b.wall-a.wall)-d)<=10,
            'non-monotonic/inconsistent actual point')
    return d


def coverage(start, end, outages, observed, cut):
    """Independent geometry only, requires fully authenticated/replayed outages from caller.
    `observed`: exact unique full decision minute integers, not reconstructed minutes.
    `cut`: actual instrumented wire cut point. Caller must verify host/device transition,
    actual lifecycle, one-use renewal, full acquisition, replay and typed cleanup first.
    """
    duration=delta(start,end)
    require(7200000<=duration<=7210000,'strict 120-minute certified duration')
    require(3600000<=delta(start,cut)<=3660000,'original actual wire-cut window')
    require(len(outages) in (1,2),'one actual wire and at most one natural recovery')
    require([o.kind for o in outages].count('WIRE_ENDED')==1 and [o.kind for o in outages].count('FIXED_ESCAPE')==len(outages)-1,
            'unrecognized/repeated/unwitnessed outage kind')
    previous=start
    for o in outages:
        require(delta(previous,o.end)>0 and o.end.wall<o.fresh.wall and delta(o.end,o.fresh)>=300000 and delta(o.fresh,end)>0,
                'unordered or overlapping actual outage or missing original minimum quiet')
        previous=o.fresh
        if o.kind=='WIRE_ENDED':
            require(0<=delta(cut,o.end)<=90000,'cut does not correspond to actual wire termination')
    require(type(observed) in (list,tuple) and all(type(v) is int for v in observed) and len(set(observed))==len(observed),
            'duplicate/noninteger decision minute')
    # Exactly original full-minute grid and overlap convention, independently
    # classify each outage. An outage does not excuse unrelated earlier/later minutes.
    full=set(range((start.wall+59999)//60000,end.wall//60000))
    obs=set(observed)
    outer=set(range(start.wall//60000,end.wall//60000+1))
    require(obs<=outer,'decision outside actual certified duration')
    for o in outages:
        require(not any(o.end.wall<=m*60000 and (m+1)*60000<=o.fresh.wall for m in obs),
                'decision in fully revoked outage minute')
    missing=full-obs
    gaps={o.kind:sorted(m for m in missing if m*60000<o.fresh.wall and (m+1)*60000>o.end.wall) for o in outages}
    credited=set().union(*(set(v) for v in gaps.values()))
    require(missing==credited,'unexplained full minute outside witnessed outages')
    return {'duration_ms':duration,'complete_grid_minutes':len(full),'completed_full_minutes':len(full&obs),
            'observed_edge_minutes':sorted(obs-full),'outage_missing_minutes':gaps,'unexplained_missing_minutes':[],
            'wire_only_original_criterion':len(outages)==1,'combined_study_geometry_only':True,
            'actual_120m_reconnect':False,'ready':False,'publish':False}
