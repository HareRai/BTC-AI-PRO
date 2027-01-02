"""Nonpublishing evidence contract for a future actual Android reconnect
study. The original Java RollingReconnectPolicy remains authoritative.
This independently checks its exact arithmetic and observed identity/coverage
receipts. Merely passing synthetic controls is not a real reconnect test."""
from interval_study import require,integer,epoch,mono
QUIET=300_000;MAX_WAIT=1_800_000;WAKE=10_000;MAX_RETRIES=3

def point(d):
    require(type(d) is dict and set(d)=={'wall','elapsed'} and epoch(d['wall']) and mono(d['elapsed']),'actual native point')
    return d['wall'],d['elapsed']

def between(a,b):
    aw,am=point(a);bw,bm=point(b)
    require(bw>=aw and bm>=am and abs((bw-aw)-(bm-am))<=10,'raw clock discontinuity')
    return bm-am

def identity(s):
    require(type(s) is dict and set(s)=={'socket','source','worker','session','acquisition','start','initialCutoff','handoff','firstCurrent','lastCurrent','decisions','initialReads','initialVerified','independentReplay','ready','publish'},'segment evidence')
    # Numeric buffer session is LOCAL to the original object and may
    # legitimately reset to 1. Exact source generation, worker context and
    # unique native socket owner token, plus actual native start, establish
    # a new connection. Never rely on session number alone.
    require(all(type(s[k]) is str and 0<len(s[k])<=128 for k in ('socket','source','worker')) and integer(s['session']) and s['session']>0,'segment identities')
    require(s['initialReads']==19 and s['initialVerified'] is True and s['independentReplay'] is True and s['ready'] is False and s['publish'] is False,'original fresh initial and independent replay')
    between(s['acquisition'],s['start']);between(s['start'],s['initialCutoff']);between(s['initialCutoff'],s['handoff'])
    require(between(s['acquisition'],s['handoff'])<95000,'original 95s initial acquisition')
    between(s['handoff'],s['firstCurrent'])
    require(between(s['initialCutoff'],s['firstCurrent'])<=25000,'original 25s rolling checkpoint continuity')
    between(s['firstCurrent'],s['lastCurrent'])
    require(type(s['decisions']) is list and len(s['decisions'])<=128,'bounded minute records')
    prior=-1
    for d in s['decisions']:
        require(type(d) is dict and set(d)=={'minute','point','completed','nativeAck','raw_and_dual_minute_agree'} and integer(d['minute']) and d['minute']>prior and
                d['completed'] is True and d['nativeAck'] is True and d['raw_and_dual_minute_agree'] is True,'duplicate/incomplete minute')
        require(point(d['point'])[0]//60000==d['minute'],'actual native decision minute')
        between(s['firstCurrent'],d['point']);between(d['point'],s['lastCurrent'])
        prior=d['minute']
    return (s['socket'],s['source'],s['worker'])

def reconnect(before,old_close,plan,after):
    """One actual nonterminal retry. No network actions or invented
    completion; raw source/worker replay must establish each segment first."""
    a=identity(before);b=identity(after)
    require(all(x!=y for x,y in zip(a,b)) and point(after['start'])[1]>point(before['start'])[1],'reused socket/source/worker')
    require(type(old_close) is dict and set(old_close)=={'point','cause','wireEligible','networkLost','timingFault','volumeFault','workerOwnerRevoked','readerJoined','ownerReleased','ready','publish'},'old invalidation evidence')
    require(old_close['ready'] is False and old_close['publish'] is False and
            old_close['timingFault'] is False and old_close['volumeFault'] is False and
            old_close['workerOwnerRevoked'] is True and old_close['readerJoined'] is True and old_close['ownerReleased'] is True,'old session not fully revoked')
    cause=old_close['cause']
    require((cause=='WIRE_ENDED' and old_close['wireEligible'] is True) or
            (cause=='NETWORK' and old_close['networkLost'] is True),'no true retry-eligible network event')
    require(len(before['decisions'])>0 and len(after['decisions'])>0,'actual complete minutes on both segments')
    between(before['lastCurrent'],old_close['point'])
    require(type(plan) is dict and set(plan)=={'cause','used','point','rateWait','quotaWait','attempt','notBefore','taken','active','rateWaitAtTake','quotaWaitAtTake'},'reconnect plan evidence')
    require(plan['cause']==cause and integer(plan['used']) and 0<=plan['used']<MAX_RETRIES and
            all(integer(plan[k]) and plan[k]>=0 for k in ('rateWait','quotaWait','notBefore','attempt','rateWaitAtTake','quotaWaitAtTake')),'original retry fields')
    between(old_close['point'],plan['point'])
    wait=max(QUIET<<plan['used'],plan['rateWait'],plan['quotaWait'])
    require(wait<=MAX_WAIT and plan['notBefore']==point(plan['point'])[1]+wait and plan['attempt']==plan['used']+1,'original cooldown/retry arithmetic')
    between(plan['point'],plan['taken'])
    taken=point(plan['taken'])[1]
    require(plan['notBefore']<=taken<=plan['notBefore']+WAKE and plan['active'] is True and
            plan['rateWaitAtTake']==0 and plan['quotaWaitAtTake']==0,'original exact single retry take')
    between(plan['taken'],after['acquisition'])
    duration=between(old_close['point'],after['firstCurrent'])
    earlier=[x['minute'] for x in before['decisions']];later=[x['minute'] for x in after['decisions']]
    require(earlier[-1]<later[0],'duplicated old decision after retry')
    # Count only exact witnessed distinct completed native minutes. All
    # intermediate missing theoretical minutes remain explicitly missing;
    # no assumption that such minutes were eligible or would trade.
    witnessed=set(earlier+later)
    gap=[m for m in range(earlier[0],later[-1]+1) if m not in witnessed]
    require(len(gap)<=240,'unexpected long evidence gap')
    return dict(conditional_reconnect_evidence=True,recovery_ms=duration,witnessed_minutes=len(witnessed),
                theoretical_missing_minutes=gap,ready=False,publish=False)

def long_coverage(study_start,study_end,before,old_close,plan,after,final_current):
    """Future controlled-reconnect 120-minute acceptance accounting.
    Each wholly covered UTC/raw-consistent minute needs an actual completed
    original decision unless it intersects the witnessed controlled outage.
    Partial edge minutes are separate, no invented 'missed strategies'."""
    r=reconnect(before,old_close,plan,after)
    duration=between(study_start,study_end)
    require(duration>=7_200_000 and duration<=7_210_000,'strict 120-minute duration')
    require(final_current is True,'final original current state not established')
    sw,se=point(study_start);ew,ee=point(study_end)
    require(between(before['firstCurrent'],study_start)<=1000 and between(study_end,after['lastCurrent'])<=2000,
            'study outside actual original current evidence')
    old_w=point(old_close['point'])[0];recover_w=point(after['firstCurrent'])[0]
    require(sw<old_w<recover_w<ew,'controlled outage outside actual study')
    observed={d['minute'] for s in (before,after) for d in s['decisions']
              if se<=point(d['point'])[1]<=ee}
    # A whole minute has the complete [start,end) raw interval inside
    # the study. Existing runtime separately proved fixed UTC endpoint
    # agreement for each decision.
    first=(sw+59999)//60000;last=ew//60000-1
    complete=set(range(first,last+1))
    missing=sorted(complete-observed)
    outage_missing=[m for m in missing if m*60000<recover_w and (m+1)*60000>old_w]
    unexpected=sorted(set(missing)-set(outage_missing))
    require(not unexpected,'unexplained full minute missing outside controlled outage')
    return dict(r,conditional_120m_coverage=True,duration_ms=duration,complete_grid_minutes=len(complete),
                completed_full_minutes=len(complete&observed),observed_edge_minutes=sorted(observed-complete),
                outage_missing_minutes=outage_missing,unexpected_missing_minutes=[],ready=False,publish=False)
