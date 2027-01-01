"""Exact two independently verified native source generations, no actual
wire cut and not a 120-minute pass. Synthetic risk profile only. Replay
never re-authenticates sanitized NTS data or publishes a strategy."""
import json,pathlib,sys
from interval_study import require
from replay_source_turnover_segment import replay
from reconnect_audit import between
from rolling_native_receipt_study import evidence
from projection_study import Point,build_hull
from long_audit_parts import iter_lines

def reproduce_escape(s,root):
    ev=s['refusal'];d=ev.get('source',ev.get('diagnostic'));details=json.loads(d['denialEvidence'])
    n=d['acceptedCount'];proof=json.loads((root/'nts-full.json').read_text())['proof']
    full=json.loads((root/'nts-source.json').read_text());first=max(0,n-12)
    require(type(n) is int and 3<=n<=365 and type(full['rows']) is list and type(full['os']) is list and
            len(full['rows'])==2+2*len(full['os']) and n<=len(full['os']) and
            all(type(x) is str for x in full['rows']+full['os']),'native archive exact record encoding')
    rows=[json.loads(x) for x in full['rows'][:2]+full['rows'][2+2*first:2+2*n]]
    clocks=[json.loads(x) for x in full['os'][first:n]]
    g,net,refs=evidence(rows,clocks,require_bracket=True,first_index=first,expected_declared=365,max_samples=12)
    if ev['event']=='source_cutoff_refused':
        points=[Point(details['pointWall'],details['pointElapsed'])]
    else:
        require(details['stage']=='fixed_verify' and details['pointsComplete'] is True,'actual proof points missing')
        points=[Point(x['wall'],x['elapsed']) for x in details['points']]
    h=build_hull(points,refs,g);f=proof['fixed'];delta=h.start_elapsed-f['originElapsed'];actual=(h.low,h.high);fixed=(f['low']+delta,f['high']+delta)
    t=s['turnover'];require(actual==(t['actualLow'],t['actualHigh']) and fixed==(t['fixedLow'],t['fixedHigh']) and (actual[0]<fixed[0] or actual[1]>fixed[1]),'independent actual fixed escape mismatch')
    return {'actual':actual,'fixed':fixed,'live_library_auth_reported':True,'cryptographic_reauthentication':False}

def verify(root):
    rows=[json.loads(l) for l in (root/'nts-reconnect.jsonl').open()]
    names=['acquisition','study_start','source_turnover','segment_result','segment_released','source_renewal_plan','source_renewal_take','acquisition','study_end','segment_result','segment_released']
    require([x.get('event') for x in rows]==names and all(x['ready'] is False and x['publish'] is False for x in rows),'exact source epoch event order')
    a,ss,t,ra,rel,plan,take,b,se,rb,relb=rows
    require(a['segment']==ra['segment']==rel['segment']==1 and b['segment']==rb['segment']==relb['segment']==2,'two source ordinals')
    require(all(x['reads']==19 and x['passed'] is True for x in (ra,rb)),'two full independent original 19-read captures')
    for r in (rel,relb):
        require(all(r[k] is True for k in ('sourceJoined','readerJoined','workerRevoked','uiCleared','ownerReleased','networkUnchanged')),'old epoch cleanup barrier')
    A=root/'reconnect-segment-1';B=root/'reconnect-segment-2'
    buttons=[json.loads(l) for l in (root/'nts-button-path.jsonl').open()]
    require([(x.get('segment'),x.get('event')) for x in buttons]==[(1,'original_poll_claimed'),(1,'original_poll_released'),(2,'original_poll_claimed'),(2,'original_poll_released')],'exact actual original button sequence')
    require(all(x['ready'] is False and x['publish'] is False for x in buttons),'button publication refused')
    for path,c,d,start,release in ((A,buttons[0],buttons[1],a,rel),(B,buttons[2],buttons[3],b,relb)):
        require(c['owner'] is True and c['empty_profile_disabled'] is True and c['selected_profile'] is True and c['native_active'] is True and
                type(c['generation']) is int and c['generation']>0 and type(c['revision']) is int and c['revision']>0,'original actual poll guard')
        require(d['owner'] is False and d['all_cleanup'] is True and d['native_active'] is False,'original actual poll cleanup')
        between(c['point'],start['waitStart']);between(release['point'],d['point'])
        configure=[x for l in iter_lines(path/'parts') if (x:=json.loads(l)).get('mode')=='configure_explicit']
        require(len(configure)==1 and configure[0]['revision']==c['revision'] and configure[0]['owner_generation']==c['generation'] and
                c['point']['elapsed']*1000<=configure[0]['before_us']<=configure[0]['after_us']<=start['point']['elapsed']*1000+1000,'exact profile and native button owner linkage')
    sa=replay(A,True);sb=replay(B,False)
    require(sa['turnover']==t and sa['study_start']==dict(wall=ss['wall'],elapsed=ss['elapsed']) and sb['study_end']==dict(wall=se['wall'],elapsed=se['elapsed']),'same original exact stage receipts')
    require(sa['source']!=sb['source'] and sa['socket']!=sb['socket'] and sa['worker']!=sb['worker'] and sa['network']==sb['network'],'fresh source/socket/worker and same validated network')
    require(plan['kind']==t['kind'] and plan['notBefore']-plan['point']['elapsed']==max(300000,plan['rateWait'],plan['quotaWait']) and 0<=plan['notBefore']-plan['point']['elapsed']<=1800000,'same original quiet/rate/quota timing')
    require(take['taken'] is True and take['active'] is True and take['networkUnchanged'] is True and take['rateWaitAtTake']==take['quotaWaitAtTake']==0 and 0<=take['point']['elapsed']-plan['notBefore']<=10000,'one fresh epoch take')
    for x,y in ((sa['lastCurrent'],ra['point']),(ra['point'],rel['point']),(rel['point'],plan['point']),(plan['point'],take['point']),(take['point'],b['point']),(b['point'],sb['start']),(sb['lastCurrent'],rb['point']),(rb['point'],relb['point'])):between(x,y)
    escape=reproduce_escape(sa,A) if t['kind']=='ACTUAL_FIXED_ESCAPE' else None
    missing=list(range(sa['decisions'][-1]['minute']+1,sb['decisions'][0]['minute']))
    return dict(actual_source_turnover=True,actual_original_dual_button=True,actual_120m_reconnect=False,kind=t['kind'],actual_fixed_escape=escape,
        no_actual_wire_cut=True,original_quiet_ms=plan['notBefore']-plan['point']['elapsed'],seconds_to_fresh_current=between({'wall':t['wall'],'elapsed':t['elapsed']},sb['firstCurrent'])/1000,
        first_completed=[x['minute'] for x in sa['decisions']],second_completed=[x['minute'] for x in sb['decisions']],between_completed_minutes=missing,
        scope='actual isolated source epoch turnover, synthetic profile, no live trade/strategy publication',ready=False,publish=False,
        first_worker_calls=sa['calls'],second_worker_calls=sb['calls'],first_steps=sa['steps'],second_steps=sb['steps'],first_native_prior_bindings=sa['native_prior_bindings'],second_native_prior_bindings=sb['native_prior_bindings'])
if __name__=='__main__':
    p=pathlib.Path(sys.argv[1])
    try:r=verify(p)
    except Exception as e:r=dict(actual_source_turnover=False,actual_120m_reconnect=False,reason=str(e)[:300],ready=False,publish=False)
    (p/'independent-source-turnover-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r['actual_source_turnover'] else 1)
