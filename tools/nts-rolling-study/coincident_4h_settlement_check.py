"""Synthetic six-period simultaneous close, real original raw sequence and
exact closed-cache behavior. No actual market; no fabricated live results."""
import copy,json,time
from datetime import datetime,timezone
import check_continuous_observation as f
import test_dual_continuous_study as t
from closed_settlement_policy import settlement_wait
from projection_study import Point,Receipt
from dual_continuous_study import DualContinuousStudy,initial_envelope
from check_dual_observation import trade_only
from check_continuous_observation import pair,updates
from app.archive import boundary
TARGET=int(datetime(2026,12,30,12,tzinfo=timezone.utc).timestamp()*1000)
old=f.BASE,t.BASE
f.BASE=t.BASE=TARGET-90000
try:
 a,b=t.make_coherent_synthetic()
 base=t.BASE;mono=t.MONO
 refs=[Receipt('synthetic',str(i),mono+i*16000,base+i*16000,base+i*16000+40,base+i*16000+60,mono+i*16000+1,base+i*16000+1) for i in range(-3,20)]
 env=initial_envelope('synthetic',t.SESSION,Point(base,mono),refs[:3],5)
 expected=['1m','4h','1h','30m','15m','5m']
 states=[];results={}
 def step(s,d,rest=None):
  pkt=dict(session=t.SESSION,startWall=base,startElapsed=mono,wall=base+d,elapsed=mono+d,first=s.next,active=True,
      admissionMode=t.MODE,frames=trade_only(updates(d)),updates=rest or [])
  return s.step(pkt,Point(base+d+1,mono+d+1),refs)
 for label,cached in [('cold',False),('warm',True)]:
  s=DualContinuousStudy(env,exact_closed_cache=cached)
  assert s.start(copy.deepcopy(a),copy.deepcopy(b),t.SETTINGS,refs)['conditional_initial']
  assert step(s,85000)['conditional_current']
  r=step(s,89950);assert r.get('diagnostic')=='MARKET_BOUNDARY_WAIT' and not r['conditional_current'] and r['needs']==[] and s.active,r
  assert all(w.prepared is None and not w.checkpoint_ready for w in s.workers)
  r=step(s,90000);assert not r['conditional_current'] and r['needs']==['period:'+p for p in expected],r
  prior=90000;request=100000
  for idx,period in enumerate(expected):
   request+=max(settlement_wait(period,base+request),max(0,boundary(period,base+request)+22000-(base+request)) if period=="4h" else 0);cutoff=request+3600
   for at in range(prior+1000,cutoff,1000):
    r=step(s,at);assert not r['conditional_current'],(period,r)
   r=step(s,cutoff,[dict(kind='period',name=period,pair=pair(period,request,t.coherent_synthetic_bars))])
   assert r.get('conditional_current')==(idx==len(expected)-1),(period,r)
   assert r['needs']==['period:'+p for p in expected[idx+1:]],(period,r)
   prior=cutoff;request+=7000
  before=time.perf_counter();r=s.prepare(Point(base+prior+2,mono+prior+2),refs)
  results[label]=dict(prepare_ms=(time.perf_counter()-before)*1000,last_step_offset=prior,receipt=r)
  assert r['conditional_prepared'],r
  states.append([w.prepared for w in s.workers])
 assert states[0]==states[1], 'cold/hot original prepare state mismatch after 6-period close'
 assert results['warm']['receipt']['exact_cache_metrics']==[dict(hits=2,rebuilds=6,appends=0,errors=0)]*2,results
 print(json.dumps(dict(scope='synthetic 6-period simultaneous boundary wait then original paired rollover, exact original prepared states equal',results=results),ensure_ascii=False))
finally:f.BASE,t.BASE=old
