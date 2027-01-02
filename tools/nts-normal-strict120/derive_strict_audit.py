from pathlib import Path
import hashlib,sys
base=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(base).hexdigest()=='0c26c5d490b1a7a492c1ccb60f26291ebdf4ebf507fb8fce970d69057be99558'
s=base.decode()
s=s.replace('NORMAL_FOREGROUND_WIRE_PASS','NORMAL_FOREGROUND_120M_PASS').replace('NORMAL_FOREGROUND_WIRE_REFUSED','NORMAL_FOREGROUND_120M_REFUSED')
def one(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
one("def verify(root):",'''def strict_coverage(start,end,ended,recover,observed):
    duration=between(start,end)
    require(7200000<=duration<=7210000,'strict actual 120-minute duration')
    require(start['wall']<ended['wall']<recover['wall']<end['wall'],'wire outage inside actual study')
    complete=set(range((start['wall']+59999)//60000,end['wall']//60000))
    missing=sorted(complete-observed)
    outage_missing=[m for m in missing if m*60000<recover['wall'] and (m+1)*60000>ended['wall']]
    require(missing==outage_missing,'unexplained full minute missing outside actual wire outage')
    return duration,complete,outage_missing

def verify(root):''')
one("    require(stop['ownerReleased'] is True",'''    for observation,r in ((a,A),(b,B)):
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
    require(stop['ownerReleased'] is True''')
one("return dict(actual_normal_wire_recovery=True,actual_normal_independent_replay=True,actual_120m_reconnect=False,","return dict(actual_normal_wire_recovery=True,actual_normal_independent_replay=True,actual_120m_reconnect=True,duration_ms=duration,complete_grid_minutes=len(complete),completed_full_minutes=len(complete&observed),observed_edge_minutes=sorted(observed-complete),outage_missing_minutes=outage_missing,unexpected_missing_minutes=[],")
s=s.replace('independent-normal-wire-replay.json','independent-normal-strict120-replay.json')
s=s.replace("sys.exit(0 if r['actual_normal_wire_recovery'] else 1)","sys.exit(0 if r.get('actual_120m_reconnect') is True else 1)")
Path(sys.argv[2]).write_text(s)
