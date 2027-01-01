"""New synthetic events only. Do not change/re-time any archived raw market
receipt. Check unchanged original dual engine with actual-style source renewals."""
import json,unittest
from test_dual_continuous_study import (p,step,coherent_synthetic_bars,ObservedInterval,MODE,BASE,MONO,SESSION,SETTINGS)
from check_continuous_observation import native_read,raw_risk,frame,updates
from check_dual_observation import trade_only
from app.market import STEPS
from projection_study import Receipt
from dual_continuous_study import initial_envelope,DualContinuousStudy
from prior_point_envelope import PriorPointEnvelope
from prior_dual_guard import PriorDualStudy
import live_core as core

def refs():
    # Independent samples generated before the simulated market; steadily
    # alternating few-ms offsets mimic bounded actual sources, not price fit.
    shifts={-3:0,-2:1,-1:0,0:2,1:-3,2:3,3:-2,4:2,5:0,6:-2,7:1,8:0,9:1}
    return [Receipt('synthetic',str(i),MONO+i*16000,BASE+i*16000,BASE+i*16000+40+shifts[i],BASE+i*16000+60+shifts[i],MONO+i*16000+1,BASE+i*16000+1) for i in range(-3,10)]

def fixture(gap):
    # Generate every synthetic response at its original scheduled synthetic
    # timestamp. No mutation of an actual prior evidence record.
    frames=[frame(0,dict(id=core.TOPIC,code=0,msg="",dataType="",data=None)),frame(0,"Ping")]
    for t in (1000,20000,40000,60000,72000):frames.extend(trade_only(updates(t)))
    risks={};periods={};o=5000
    for n in reversed(tuple(STEPS)):
        if n=='1m':
            for label in ('contracts','premiumIndex','fundingRate'):
                risks[label]=raw_risk(label,o);o+=gap
        ps=[]
        for _ in range(2):
            ps.append(native_read(o,**coherent_synthetic_bars(n,o)));o+=gap
        periods[n]=ps
    cutoff=p(73000)
    return dict(session=SESSION,startWall=BASE,startElapsed=MONO,wall=cutoff.wall,elapsed=cutoff.elapsed,frames=frames,riskInputs=risks,admissionMode=MODE),periods

class ReservedDual(unittest.TestCase):
    def make(self,extra=True):
        r=refs();f=initial_envelope('synthetic',SESSION,p(0),r[:3],20)
        e=PriorPointEnvelope(f);gap=3500+f.high-f.low if extra else 3500
        a,b=fixture(gap);s=PriorDualStudy(e);v=s.start(a,b,SETTINGS,r)
        return s,r,v
    def test_reserved_synthetic_original_full_and_two_phase(self):
        s,r,v=self.make();self.assertTrue(v.get('conditional_initial'),v)
        self.assertTrue(step(s,r,74000)['conditional_current'])
        self.assertTrue(s.prepare(p(74002),r)['conditional_prepared'])
        self.assertTrue(step(s,r,74100)['conditional_current'])
        v=s.finalize(p(74102),r);self.assertTrue(v['conditional_decision_completed']);self.assertFalse(v['publish'])
    def test_unreserved_synthetic_refuses_original_pacing(self):
        s,r,v=self.make(False);self.assertFalse(v.get('conditional_initial',False));self.assertFalse(s.active)
    def test_future_event_remains_terminal(self):
        s,r,v=self.make();self.assertTrue(v.get('conditional_initial'),v)
        frames=trade_only(updates(74000));f=frames[-1];z=json.loads(f['raw']);z['data'][0]['T']+=1000;f['raw']=json.dumps(z)
        v=step(s,r,74000,frames);self.assertFalse(s.active);self.assertFalse(v['publish'])
    def test_exact_original_dual_worker_interval_11ms(self):
        s,r,v=self.make();self.assertTrue(v.get('conditional_initial'),v)
        d=74000
        packet=dict(session=SESSION,startWall=BASE,startElapsed=MONO,wall=BASE+d,elapsed=MONO+d,
                    first=s.next,active=True,admissionMode=MODE,frames=trade_only(updates(d)),updates=[])
        x=s.step(packet,ObservedInterval(BASE+d+8,MONO+d+5,MONO+d+16),r)
        self.assertTrue(x.get('conditional_current'),x)
        self.assertFalse(x['publish'])
    def test_worker_interval_outside_original_raw_clock_remains_refused(self):
        s,r,v=self.make();self.assertTrue(v.get('conditional_initial'),v)
        d=74000
        packet=dict(session=SESSION,startWall=BASE,startElapsed=MONO,wall=BASE+d,elapsed=MONO+d,
                    first=s.next,active=True,admissionMode=MODE,frames=trade_only(updates(d)),updates=[])
        x=s.step(packet,ObservedInterval(BASE+d+8,MONO+d+5,MONO+d+19),r)
        self.assertFalse(s.active);self.assertFalse(x['publish'])
    def test_exact_raw_point_never_retimed(self):
        s,r,v=self.make();self.assertTrue(v.get('conditional_initial'),v)
        b=s.env.at(p(73000))
        self.assertTrue(step(s,r,74000)['conditional_current']);self.assertEqual(s.env.at(p(73000)),b)

if __name__=='__main__':unittest.main()
