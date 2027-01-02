"""Isolated nonpublishing performance study of the ORIGINAL analysis cache.

Only an exact same-config, same-period, same decoded closed rows and same
anchor cache hit may reuse deterministic indicator computation. Every new or
changed history/anchor forces a cold original rebuild; no append shortcut,
risk input, quote, observation time, decision or strategy is cached.
Original Engine.run, original capture/status/validation, original signals
and original independent two-phase decisions still execute for each endpoint.
Two separate engines are scoped to one native socket and discarded on close.
"""
from contextlib import contextmanager
from copy import deepcopy
import app.analysis.service as svc
from interval_study import require

OriginalEngine=svc.Engine
OriginalCache=svc.Cache

class ExactHitCache(OriginalCache):
    def get(self,i,rows,p,anchors):
        key=(svc.VERSION,p.version,i)
        old=self.entries.get(i)
        exact=(old is not None and old[0]==key and old[1]==rows and old[2]==anchors and
               old[4].get("input_hash")==svc.fingerprint([key,rows,anchors]))
        if old is not None and not exact:
            # Original Cache supports append, but this experiment deliberately
            # does not use it: changed inputs always rebuild original series.
            self.entries.pop(i,None)
        result,series=super().get(i,rows,p,anchors)
        if not exact:
            entry=self.entries[i]
            self.entries[i]=(entry[0],deepcopy(entry[1]),deepcopy(entry[2]),entry[3],entry[4])
        # Downstream original combine/detect/plot may use nested structures.
        # Never let a previously returned result mutate retained computation.
        return deepcopy(result),deepcopy(series)

def new_engine():
    require(svc.Engine is OriginalEngine,'unexpected original engine identity')
    e=OriginalEngine()
    e.cache=ExactHitCache()
    return e

@contextmanager
def original_engine_owner(engine):
    """Single-caller isolated Worker only, like original capture clock patch.
    Keep the original analysis function untouched; it constructs Engine()
    and receives this exact original instance for the current endpoint."""
    require(type(engine) is OriginalEngine and type(engine.cache) is ExactHitCache and svc.Engine is OriginalEngine,
            'exact original analysis engine scope')
    try:
        svc.Engine=lambda:engine
        yield
    finally:
        svc.Engine=OriginalEngine

def warm_closed_cache(worker,engine,observed):
    # Do not prepare a private candidate or store the analysis. The original
    # captured market history must already be valid under that endpoint;
    # only its deterministic exact-row cache is prewarmed.
    from two_phase_eval import original_analysis
    require(worker.prepared is None and worker.observation is not None,'original initial state')
    with worker._clock(observed), original_engine_owner(engine):
        o=worker.observation
        _,captured=original_analysis(o,o.generation)
        require(captured['ready'] is True and len(engine.cache.entries)==8 and engine.cache.counts['rebuilds']==8 and
                engine.cache.counts['errors']==0 and engine.cache.counts['appends']==0,
                'exact 8-period closed history cache prewarm refused')
    require(worker.prepared is None,'warmup must not prepare strategy')
    return True

def counters(engine):
    c=engine.cache.counts
    return dict(hits=c['hits'],rebuilds=c['rebuilds'],appends=c['appends'],errors=c['errors'])

def delta(before,after):
    return {k:after[k]-before[k] for k in before}
