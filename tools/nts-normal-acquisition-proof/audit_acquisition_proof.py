"""Actual strict natural fixed escape and normal UI source recovery study only.
No fabricated sample, source replacement, wire cut, or 120-minute assertion.
The previous normal strict failure is not reclassified.
"""
import json,pathlib,sys
from interval_study import require
from replay_callback_escape import replay
from acquisition_timeline import verify_acquisition
from reconnect_audit import between
from rolling_native_receipt_study import evidence
from projection_study import Point,build_hull

def reproduce_escape(s,root):
    ev=s['refusal'];d=ev.get('source',ev.get('diagnostic'));details=json.loads(d['denialEvidence'])
    n=d['acceptedCount'];proof=json.loads((root/'nts-full.json').read_text())['proof']
    full=json.loads((root/'nts-source.json').read_text());first=max(0,n-12)
    # The native archive serializes each entire record as a raw JSON string.
    # Decode exactly once using Python integer precision; never rewrite raw evidence.
    require(type(n) is int and 3<=n<=365 and type(full['rows']) is list and type(full['os']) is list and
            len(full['rows'])==2+2*len(full['os']) and n<=len(full['os']) and
            all(type(x) is str for x in full['rows']+full['os']),'native archive exact record encoding')
    rows=[json.loads(x) for x in full['rows'][:2]+full['rows'][2+2*first:2+2*n]]
    clocks=[json.loads(x) for x in full['os'][first:n]]
    g,net,refs=evidence(rows,clocks,require_bracket=True,first_index=first,expected_declared=365,max_samples=12)
    if ev['event']=='source_cutoff_refused':
        points=[Point(details['pointWall'],details['pointElapsed'])]
    elif ev['event']=='source_callback_refused':
        require(details['stage']=='fixed_current' and details['phase']=='rolling_current_batch' and
            details['generation']==g and details['network']==net and details['acceptedCount']==n and
            refs[-1].uid==details['priorUid'] and refs[-1].delivered==details['priorDeliveryElapsed'] and
            refs[-1].delivered_wall==details['priorDeliveryWall'] and refs[-1].delivered<details['pointElapsed'] and
            refs[-1].delivered_wall<=details['pointWall'],'actual terminal reference selection')
        points=[Point(details['pointWall'],details['pointElapsed'])]
    else:
        require(details['stage']=='fixed_verify' and details['pointsComplete'] is True,'actual proof points missing')
        points=[Point(x['wall'],x['elapsed']) for x in details['points']]
    h=build_hull(points,refs,g);f=proof['fixed'];delta=h.start_elapsed-f['originElapsed'];actual=(h.low,h.high);fixed=(f['low']+delta,f['high']+delta)
    t=s['turnover'];require(actual==(t['actualLow'],t['actualHigh']) and fixed==(t['fixedLow'],t['fixedHigh']) and (actual[0]<fixed[0] or actual[1]>fixed[1]),'independent actual fixed escape mismatch')
    if ev['event']=='source_callback_refused':
        expected=f"current batch fixed escape actual=[{actual[0]},{actual[1]}] fixed=[{fixed[0]},{fixed[1]}]"
        require(details['fixedReason']==expected and details['ledgerReason']=='conditional reference available','exact native currentBatch arithmetic')
    return {'actual':actual,'fixed':fixed,'refusal_event':ev['event'],'live_library_auth_reported':True,'cryptographic_reauthentication':False}

def verify(root):
    lines=(root/'market-online.txt').read_text().splitlines()
    require(any('NORMAL_NATURAL_SOURCE_PASS ready=false publish=false' in l for l in lines) and not any('NORMAL_NATURAL_SOURCE_REFUSED' in l for l in lines),'actual terminal normal natural outcome')
    rows=[json.loads(l) for l in lines if l.startswith('{')]
    require([x.get('event') for x in rows]==['initial_current','source_plan_seen','fresh_source_owner','fresh_duration','final_cleanup'] and all(x['ready'] is False and x['publish'] is False for x in rows),'exact original natural source lifecycle')
    a,p,c,b,z=rows
    for x,y in zip(rows,rows[1:]):between(x['point'],y['point'])
    paths=sorted(root.glob('epoch-*'))
    require(len(paths)==2 and all(x.is_dir() and not x.is_symlink() for x in paths),'two actual native owner epochs')
    segments=[replay(x) for x in paths]
    require({r['ownerJob'] for r in segments}=={a['ownerJob'],c['ownerJob']},'typed owner job identity')
    A=next(x for x in segments if x['ownerJob']==a['ownerJob']);B=next(x for x in segments if x['ownerJob']==c['ownerJob'])
    ap=paths[segments.index(A)]
    require(a['ownerJob']==p['ownerJob']<c['ownerJob']==b['ownerJob']==z['ownerJob'] and len({x['ownerGeneration'] for x in rows+segments})==1,'actual unchanged typed generation')
    require(A['endKind']=='FIXED_ESCAPE' and A['turnover']['kind']=='ACTUAL_FIXED_ESCAPE' and A['refusal'] is not None and B['endKind']=='STOPPED' and B['turnover'] is None and B['refusal'] is None,'actual natural fixed escape only')
    require(A['network']==B['network'] and A['source']!=B['source'] and A['socket']!=B['socket'] and A['worker']!=B['worker'],'same validated network and distinct source/socket/worker')
    require(A['cleanup']['networkEnded'] is False and B['cleanup']['networkEnded'] is False and 'cause=OWNER_CLOSE' in A['cleanup']['termination'],'no source escape substituted by wire loss')
    escape=reproduce_escape(A,ap)
    ended={k:A['turnover'][k] for k in ('wall','elapsed')}
    require(p['oldCleanup'] is True and p['oldOwnerReleased'] is True and p['sourceRevoked'] is True and p['socketRevoked'] is True,'old actual revocation and complete cleanup')
    require(all(x['defaultValidated'] is True for x in (a,p,c,b)) and c['sourceRenewals']==1,'actual validated original one-use source renewal')
    require(type(p['notBefore']) is int and 300000<=p['notBefore']-ended['elapsed']<=1810000 and p['point']['elapsed']<p['notBefore'] and c['notBefore']==p['notBefore'] and 0<=c['point']['elapsed']-p['notBefore']<=10000 and B['start']['elapsed']>=p['notBefore'],'original quiet and automatic owner claim')
    bp=paths[segments.index(B)]
    phases=[verify_acquisition(ap,A,a,a),verify_acquisition(bp,B,b,c)]
    require(b['claimElapsed']==c['claimElapsed']>=p['notBefore'] and b['acquisitionElapsed']>=c['claimElapsed'] and
        c['point']['elapsed']>=c['claimElapsed'],'exact claim then certified fresh market acquisition after quiet')
    for o,r in ((a,A),(b,B)):
        require(o['initialReads']==r['initialReads']==19 and o['firstCurrentElapsed']==r['firstCurrent']['elapsed'],'actual exact public market capture')
        acq=o['acquisitionElapsed']
        require(type(acq) is int and 0<=acq<=r['start']['elapsed']<=r['initialCutoff']['elapsed']<=r['handoff']['elapsed'] and r['handoff']['elapsed']-acq<95000 and 0<=between(r['initialCutoff'],r['firstCurrent'])<=25000,'unchanged original acquisition/handoff deadlines')
        m=[v['minute'] for v in r['decisions']]
        require(len(m)>=4 and m==list(range(m[0],m[-1]+1)),'no missing minute inside actual source epoch')
    require(B['lastCurrent']['elapsed']>=b['lastCertifiedCurrentElapsed']>=B['firstCurrent']['elapsed']+240000 and
        B['lastCurrent']['elapsed']-B['firstCurrent']['elapsed']>=240000 and 4<=b['completed']<=len(B['decisions']),
        'fresh actual certified four-minute duration')
    for x,y in ((A['firstCurrent'],a['point']),(a['point'],ended),(A['lastCurrent'],ended),(ended,p['point']),(p['point'],c['point']),(B['start'],B['firstCurrent']),(B['firstCurrent'],B['lastCurrent']),(B['lastCurrent'],z['point'])):between(x,y)
    require(z['ownerReleased'] is True and z['nativeActive'] is False and z['noRetry'] is True,'actual final original stop and cleanup')
    m1=[x['minute'] for x in A['decisions']];m2=[x['minute'] for x in B['decisions']]
    require(m2[0]>m1[-1],'chronological disjoint source epochs')
    require(escape['refusal_event']=='source_callback_refused','natural recovery occurred but target currentBatch callback escape not witnessed')
    return dict(actual_normal_natural_source_recovery=True,actual_120m_reconnect=False,actual_fixed_escape=escape,original_quiet_ms=p['notBefore']-ended['elapsed'],seconds_to_fresh_current=between(ended,B['firstCurrent'])/1000,acquisition_phases=phases,epochs=[A,B],between_completed_minutes=list(range(m1[-1]+1,m2[0])),ready=False,publish=False)
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1])
    try:r=verify(root)
    except Exception as e:r=dict(actual_normal_natural_source_recovery=False,actual_120m_reconnect=False,reason=str(e)[:300],ready=False,publish=False)
    (root/'independent-normal-natural-source-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r.get('actual_normal_natural_source_recovery') is True else 1)
