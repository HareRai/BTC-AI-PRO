"""Actual bounded long-mode early cancellation, only isolated Android time.
Synthetic session identifier 123, real raw NTS samples/OS timestamps and
actual clock points. No market, strategy, full 120m, or clock authority.
"""
import json,sys,pathlib
from interval_study import require
from projection_study import Point,build_hull
from rolling_native_receipt_study import evidence
from rolling_reference_chain import RollingReferenceChain

def replay(text):
    require(text.splitlines().count('NTS_STREAM_CANCELED attempts=5 samples=5 ready=false publish=false')==1 and 'NTS_STREAM_REFUSED' not in text,'actual owner cancellation')
    def rows(tag):return [json.loads(l[len(tag)+1:]) for l in text.splitlines() if l.startswith(tag+' ')]
    raw=rows('NTS_STREAM_RAW');os=rows('NTS_STREAM_OS')
    require(len(raw)==12 and len(os)==5,'exact real long-mode prefix')
    g,net,refs=evidence(raw,os,require_bracket=True,expected_declared=365,max_samples=12)
    for i in range(1,len(refs)):
        require(raw[2+2*i]['m0_ns']-raw[3+2*(i-1)]['m1_ns']>=20000000000,'actual long-mode minimum 20 seconds')
    pts=[Point(p['wall'],p['elapsed']) for p in rows('NTS_STREAM_POINT')];require(len(pts)>=2,'actual clock-only points')
    h=build_hull(pts,refs,g);reported=rows('NTS_STREAM_HULL')
    require(reported==[{'origin':h.start_elapsed,'low':h.low,'high':h.high,'width':h.high-h.low}],'native/independent dynamic hull')
    proof=rows('NTS_STREAM_ROLLING_PROOF');require(len(proof)==1,'actual fixed proof')
    p=proof[0]
    require(p['kind']=='native-nts-fixed-rolling-research-v1' and p['marketSession']==123 and p['generation']==g and p['network']==net and p['firstIndex']==0 and p['acceptedCount']==5 and p['rows']==raw and p['os']==os and p['ready'] is False and p['publish'] is False and p['attemptPending'] is False,'actual source slice shape')
    c=RollingReferenceChain(123);require(c.accept(123,p['firstIndex'],p['rows'],p['os']) is not None,'isolated chain')
    # Frozen predetermined margin, chosen from prior refs only (not after
    # later samples or after studying market data).
    first=pts[0];prior=[r for r in refs if r.delivered<first.elapsed]
    own=build_hull([first],prior,g);lo,hi=own.low-20,own.high+20
    require(p['fixed']=={'originWall':first.wall,'originElapsed':first.elapsed,'low':lo,'high':hi} and hi-lo<=300,'fixed clock-only origin')
    require(lo<=h.low<=h.high<=hi,'fixed envelope escaped')
    # Proof's observation point is actual native clock, not a missing/historical point.
    verify_at=Point(p['capturedWall'],p['capturedElapsed'])
    require(verify_at.elapsed>=pts[-1].elapsed and verify_at.elapsed-pts[-1].elapsed<=2000,'actual fixed proof handoff')
    require(all(r.delivered<=verify_at.elapsed for r in refs),'receipt after proof')
    return {'scope':'actual isolated Android extended-source early cancellation; synthetic market session identifier only',
        'authenticated_samples':5,'actual_attempts':5,'predeclared_extended_count':365,'minimum_query_gap_ms':20000,
        'fixed_reference_width_ms':hi-lo,'actual_points':len(pts),'actual_hull_width_ms':h.high-h.low,
        'fixed_chain_verified':True,'full_120m':False,'actual_market':False,'ready':False,'publish':False}
if __name__=='__main__':print(json.dumps(replay(pathlib.Path(sys.argv[1]).read_text()),indent=2))
