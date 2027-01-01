"""Independent actual normal controlled-wire short verification only.

Uses exact previously passed passive replay unchanged for each real owner
epoch. No fabricated input, missing-minute completion, or 120-minute claim.
"""
import json,sys,pathlib,re,hashlib
from interval_study import require
from replay_normal_foreground import replay
from reconnect_audit import between

def read_events(root):
    lines=(root/'market-online.txt').read_text().splitlines()
    require(any('NORMAL_FOREGROUND_120M_PASS ready=false publish=false' in l for l in lines) and not any('NORMAL_FOREGROUND_120M_REFUSED' in l for l in lines),'actual instrumentation terminal outcome')
    rows=[json.loads(l) for l in lines if l.startswith('{')]
    require([x.get('event') for x in rows]==['cut_request','actual_network_lost','wire_plan_seen','actual_network_restored','fresh_owner_claimed','fresh_duration','final_cleanup'],'exact actual normal network lifecycle')
    require(all(x['ready'] is False and x['publish'] is False for x in rows),'no publication')
    for a,b in zip(rows,rows[1:]):between(a['point'],b['point'])
    return rows

def host_cut(root):
    rows=[json.loads(l) for l in (root/'host-network-cut.jsonl').read_text().splitlines()]
    require(len(rows)==6 and rows[0].get('event')=='actual_cut_command' and rows[-1].get('event')=='network_reenabled','one actual host cut')
    cmds=[['shell','svc','data','disable'],['shell','svc','wifi','disable'],['shell','svc','wifi','enable'],['shell','svc','data','enable']]
    require([x.get('command') for x in rows[1:-1]]==cmds and all(x['returncode']==0 for x in rows[1:-1]),'real isolated interface commands')
    require(all(type(x.get('host_monotonic_ns')) is int and type(x.get('host_wall_ns')) is int for x in rows),'actual host timing types')
    require(all(a['host_monotonic_ns']<=b['host_monotonic_ns'] and a['host_wall_ns']<=b['host_wall_ns'] for a,b in zip(rows,rows[1:])),'actual host timing order')
    require(rows[3]['host_monotonic_ns']-rows[2]['host_monotonic_ns']>=12000000000,'actual offline interval >=12s')
    return (rows[3]['host_monotonic_ns']-rows[2]['host_monotonic_ns'])/1e9

def strict_coverage(start,end,ended,recover,observed):
    duration=between(start,end)
    require(7200000<=duration<=7210000,'strict actual 120-minute duration')
    require(start['wall']<ended['wall']<recover['wall']<end['wall'],'wire outage inside actual study')
    complete=set(range((start['wall']+59999)//60000,end['wall']//60000))
    missing=sorted(complete-observed)
    outage_missing=[m for m in missing if m*60000<recover['wall'] and (m+1)*60000>ended['wall']]
    require(missing==outage_missing,'unexplained full minute missing outside actual wire outage')
    return duration,complete,outage_missing

def verify(root):
    a,lost,plan,up,claim,b,stop=read_events(root)
    host_seconds=host_cut(root)
    paths=sorted(root.glob('epoch-*'))
    require(len(paths)==2 and all(x.is_dir() and not x.is_symlink() for x in paths),'two exact actual owner captures')
    segments=[replay(x) for x in paths]
    require({r['ownerJob'] for r in segments}=={a['ownerJob'],claim['ownerJob']},'actual owner job identity')
    A=next(r for r in segments if r['ownerJob']==a['ownerJob']);B=next(r for r in segments if r['ownerJob']==claim['ownerJob'])
    require(a['ownerJob']<claim['ownerJob'] and a['ownerGeneration']==plan['ownerGeneration']==claim['ownerGeneration']==b['ownerGeneration']==stop['ownerGeneration']==A['ownerGeneration']==B['ownerGeneration'] and
        a['ownerJob']==plan['ownerJob'] and claim['ownerJob']==b['ownerJob']==stop['ownerJob'],'exact original typed owner generation')
    require(A['endKind']=='WIRE_ENDED' and B['endKind']=='STOPPED' and A['turnover'] is None and B['turnover'] is None and B['refusal'] is None,
        'actual wire loss, not planned source retirement or terminal refusal')
    require(A['source']!=B['source'] and A['worker']!=B['worker'] and A['socket']!=B['socket'],'no old clock/socket/worker reuse')
    require(A['cleanup']['networkEnded'] is True and B['cleanup']['networkEnded'] is False and 'wire_eligible=true' in A['cleanup']['termination'],'actual original wire eligible termination')
    w=re.search(r' elapsed=(\d+) wall=(\d+) ',A['cleanup']['termination'])
    require(w is not None,'actual termination coordinate')
    ended=dict(elapsed=int(w[1]),wall=int(w[2]))
    for x,y in [(A['firstCurrent'],A['lastCurrent']),(A['lastCurrent'],ended),(a['point'],ended),
                (ended,plan['point']),(plan['point'],claim['point']),(claim['point'],B['start']),
                (B['start'],B['firstCurrent']),(B['firstCurrent'],B['lastCurrent']),(B['lastCurrent'],stop['point'])]:between(x,y)
    require(a['defaultValidated'] is True and lost['defaultValidated'] is False and up['defaultValidated'] is True and claim['defaultValidated'] is True and b['defaultValidated'] is True,'actual Android validated default transitions')
    require(plan['oldCleanup'] is True and plan['oldOwnerReleased'] is True and plan['attempt']==1 and type(plan['notBefore']) is int and
        300000<=plan['notBefore']-ended['elapsed']<=1810000 and plan['point']['elapsed']<plan['notBefore'] and
        claim['notBefore']==plan['notBefore'] and 0<=claim['point']['elapsed']-plan['notBefore']<=10000 and B['start']['elapsed']>=plan['notBefore'],'original reconnect quiet and automatic claim')
    for observation,r in ((a,A),(b,B)):
        require(observation['initialReads']==r['initialReads']==19 and observation['completed']>=4 and observation['completed']<=len(r['decisions']) and
            observation['firstCurrentElapsed']==r['firstCurrent']['elapsed'] and r['lastCurrent']['elapsed']-r['firstCurrent']['elapsed']>=240000,'actual full capture and independent current duration')
        minutes=[x['minute'] for x in r['decisions']]
        require(minutes==list(range(minutes[0],minutes[-1]+1)),'actual minute continuity inside epoch')
    for observation,r in ((a,A),(b,B)):
        acq=observation['acquisitionElapsed']
        require(type(acq) is int and acq>=0 and acq<=r['start']['elapsed']<=r['initialCutoff']['elapsed']<=r['handoff']['elapsed'] and
            r['handoff']['elapsed']-acq<95000 and 0<=between(r['initialCutoff'],r['firstCurrent'])<=25000,
            'original actual acquisition and handoff deadlines')
    require(B['start']['elapsed']>=plan['notBefore'] and b['acquisitionElapsed']>=plan['notBefore'],'actual normal fresh acquisition after quiet')
    require(plan['sourceRevoked'] is True and plan['socketRevoked'] is True,'actual old native current identities revoked')
    require(0<=between(a['point'],lost['point'])<=20000,'actual controlled network loss within original bound')
    start=A['firstCurrent'];end=B['lastCurrent']
    require(3600000<=between(start,a['point'])<=3660000,'actual predeclared 60-minute cut window')
    require(a['studyTargetElapsed']==b['studyTargetElapsed']==start['elapsed']+7205000 and
        0<=between(end,b['point'])<=2000 and b['point']['elapsed']>=b['studyTargetElapsed'],'actual final original current and target')
    observed={x['minute'] for r in (A,B) for x in r['decisions'] if start['elapsed']<=x['point']['elapsed']<=end['elapsed']}
    duration,complete,outage_missing=strict_coverage(start,end,ended,B['firstCurrent'],observed)
    require(stop['ownerReleased'] is True and stop['nativeActive'] is False and stop['noRetry'] is True,'actual fresh owner stop, no retry')
    m1=[x['minute'] for x in A['decisions']];m2=[x['minute'] for x in B['decisions']]
    require(m2[0]>m1[-1],'chronological disjoint epochs')
    return dict(actual_normal_wire_recovery=True,actual_normal_independent_replay=True,actual_120m_reconnect=True,duration_ms=duration,complete_grid_minutes=len(complete),completed_full_minutes=len(complete&observed),observed_edge_minutes=sorted(observed-complete),outage_missing_minutes=outage_missing,unexpected_missing_minutes=[],
        actual_offline_host_seconds=host_seconds,original_quiet_ms=plan['notBefore']-ended['elapsed'],
        seconds_to_fresh_current=between(ended,B['firstCurrent'])/1000,epochs=[A,B],between_completed_minutes=list(range(m1[-1]+1,m2[0])),
        cryptographic_reauthentication=False,ready=False,publish=False)
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1])
    try:r=verify(root)
    except Exception as e:r=dict(actual_normal_wire_recovery=False,actual_120m_reconnect=False,reason=str(e)[:300],ready=False,publish=False)
    (root/'independent-normal-strict120-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r.get('actual_120m_reconnect') is True else 1)
