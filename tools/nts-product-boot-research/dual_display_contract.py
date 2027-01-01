"""Local product integration research only: a bounded explanation from two
already-completed ORIGINAL private decisions. Not a current receipt, native
callback, strategy publication, journal authorization, or shipping implementation.
"""
from copy import deepcopy

KEYS={'at','as_of','reason','periods','families'}
REASONS={'关键周期冲突','行情或结构变化','无合格候选或风控拒绝','独立风控验证未通过',
         '候选通过独立校验，尚未发布',*{f'{p} 极端波动' for p in ('1m','5m','15m','30m','1h','4h','1d','1w')}}

def pair(v):
    return type(v) in (tuple,list) and len(v)==2 and all(type(x) is int and x>0 for x in v) and v[0]<=v[1]

def shape(v):
    return (type(v) is dict and set(v)==KEYS and type(v['at']) is int and type(v['as_of']) is int and
            type(v['reason']) is str and v['reason'] in REASONS and
            type(v['periods']) is list and len(v['periods'])==8 and all(type(x) is int and -1<=x<=1 for x in v['periods']) and
            type(v['families']) is list and len(v['families'])==6 and all(type(x) is int and 0<=x<=2 for x in v['families']))

def compared_explanation(views,prepared_bounds,final_bounds,raw_minute,*,completed,candidate,rollback_agreed):
    """Do not select one corrected endpoint or assign a fictitious timestamp.

    Only original analysis snapshots may be passed by a future integration;
    exact bounds must be bound to the qualified prepare and finalize receipts.
    Return a frozen explanation with full interval endpoints, never price or
    ticket. Native owner/callback/deadline/current-ack checks are still required
    separately immediately before any display. Candidate rendering additionally
    requires both original native cumulative rollback rehearsals (not a commit).
    """
    if (completed is not True or type(candidate) is not bool or type(rollback_agreed) is not bool or
        (candidate and not rollback_agreed) or type(raw_minute) is not int or raw_minute<=0 or
        not pair(prepared_bounds) or not pair(final_bounds) or type(views) not in (tuple,list) or len(views)!=2 or not all(shape(v) for v in views)):
        return None
    lo,hi=views
    if ((lo['at'],hi['at'])!=tuple(final_bounds) or (lo['as_of'],hi['as_of'])!=tuple(prepared_bounds) or
        any(not 0<=v['at']-v['as_of']<=8000 for v in views) or
        final_bounds[1]-prepared_bounds[0]>8000 or
        any(t//60000!=raw_minute for t in (*prepared_bounds,*final_bounds)) or
        any(lo[k]!=hi[k] for k in ('reason','periods','families'))):
        return None
    # Only safe bounded original explanation fields. A raw/minute label is
    # not substituted for either endpoint; the retained interval is explicit.
    return {'analysis_interval':list(prepared_bounds),'decision_interval':list(final_bounds),
            'minute':raw_minute,'reason':lo['reason'],'periods':deepcopy(lo['periods']),
            'families':deepcopy(lo['families']),'publish':False,'current':False}
