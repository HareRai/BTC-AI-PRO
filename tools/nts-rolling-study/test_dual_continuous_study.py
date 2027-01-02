"""Synthetic dual continuous-state controls. Never actual market/strategy."""
import copy,json,unittest
from decimal import Decimal
from app.market import STEPS
from app.archive import boundary
import live_core as core
from check_dual_observation import packet,trade_only,updates,MODE
from check_continuous_observation import BASE,MONO,SETTINGS,SESSION,initial
from projection_study import Point,Receipt
from dual_continuous_study import DualContinuousStudy,initial_envelope,equal_private_economics,ObservedInterval

def p(offset):return Point(BASE+offset,MONO+offset)
def refs():
    return [Receipt('synthetic',str(i),MONO+i*16000,BASE+i*16000,BASE+i*16000+40,BASE+i*16000+60,MONO+i*16000+1,BASE+i*16000+1) for i in range(-3,10)]
def make():
    rp=refs();init,bars=packet();e=initial_envelope('synthetic',SESSION,p(0),rp[:3],5)
    s=DualContinuousStudy(e);res=s.start(init,bars,SETTINGS,rp)
    assert res.get('conditional_initial') is True,res
    assert all(o.observation is not None for o in s.workers)
    return s,rp
def step(s,rp,d,frames=None):
    packet=dict(session=SESSION,startWall=BASE,startElapsed=MONO,wall=BASE+d,elapsed=MONO+d,
                first=s.next,active=True,admissionMode=MODE,frames=trade_only(updates(d)) if frames is None else frames,updates=[])
    return s.step(packet,p(d+1),rp)
def coherent_synthetic_bars(period,offset):
    # Deterministic synthetic minute path aggregated analytically into
    # exact adjacent OHLCV; no real exchange data/decision claimed.
    end=boundary(period,BASE+offset);st=STEPS[period]
    def price(t):return 5000000+(t-BASE)//60000
    def x(v):return str(Decimal(v)/100)
    rows=[]
    for i in range(300,0,-1):
        t=end-i*st;o=price(t);c=price(t+st)
        rows.append(dict(time=t,open=x(o),close=x(c),high=x(c+200),low=x(o-200),volume=str(st//60000)))
    return dict(end=end,rows=rows)
def make_coherent_synthetic():
    a,b=initial(coherent_synthetic_bars);a["admissionMode"]=MODE
    a["frames"]=trade_only(a["frames"]);a["frames"][0]["raw"]=json.dumps(dict(id=core.TOPIC,code=0,msg="",dataType="",data=None))
    return a,b
class DualStudyChecks(unittest.TestCase):
    def test_mapped_worker_prior_interval(self):
        s,rp=make()
        d=74000
        packet=dict(session=SESSION,startWall=BASE,startElapsed=MONO,wall=BASE+d,elapsed=MONO+d,
                    first=s.next,active=True,admissionMode=MODE,frames=trade_only(updates(d)),updates=[])
        v=s.step(packet,ObservedInterval(BASE+d+4,MONO+d+2,MONO+d+6),rp)
        self.assertTrue(v.get('conditional_current'),v)
        self.assertEqual(s.last_observed,p(d+6).__class__(BASE+d+4,MONO+d+6))
        # Uncertain upper handoff exceeding original deadline must refuse.
        v=s.prepare(ObservedInterval(BASE+d+1996,MONO+d+1992,MONO+d+2001),rp)
        self.assertFalse(v.get('conditional_prepared',False))
        self.assertFalse(s.active)
    def test_exact_both_current(self):
        s,rp=make();v=step(s,rp,74000)
        self.assertTrue(v.get('conditional_current'),v);self.assertFalse(v['ready']);self.assertFalse(v['publish'])
        self.assertTrue(s.active)
    def test_original_negative_two_phase_completes(self):
        a,b=make_coherent_synthetic();rp=refs()
        s=DualContinuousStudy(initial_envelope("synthetic",SESSION,p(0),rp[:3],5))
        self.assertTrue(s.start(a,b,SETTINGS,rp)["conditional_initial"])
        self.assertTrue(step(s,rp,74000)["conditional_current"])
        self.assertTrue(s.prepare(p(74002),rp)["conditional_prepared"])
        self.assertTrue(step(s,rp,74100)["conditional_current"])
        r=s.finalize(p(74102),rp)
        self.assertTrue(r["conditional_decision_completed"]);self.assertFalse(r["conditional_candidate_agreement"]);self.assertFalse(r["publish"])
    def test_no_false_completed_decision(self):
        s,rp=make();self.assertTrue(step(s,rp,74000)['conditional_current'])
        v=s.prepare(p(74002),rp);self.assertFalse(v['conditional_prepared'])
        self.assertTrue(step(s,rp,74100)['conditional_current'])
        res=s.finalize(p(74102),rp)
        self.assertFalse(res['conditional_decision_completed'])
        self.assertFalse(res['conditional_candidate_agreement'])
        self.assertFalse(res['publish'])
    def test_raw_future_refused_not_retimed(self):
        s,rp=make();frames=trade_only(updates(74000));row=json.loads(frames[-1]['raw']);row['data'][0]['T']+=1000;frames[-1]['raw']=json.dumps(row)
        v=step(s,rp,74000,frames)
        self.assertFalse(v['ready']);self.assertFalse(s.active)
    def test_rolling_reference_escape_or_stale(self):
        s,rp=make();v=step(s,rp[:3],74000)
        self.assertFalse(s.active);self.assertFalse(v['publish'])
    def test_original_close_boundary_withholds_until_both_refresh(self):
        from check_continuous_observation import pair
        a,b=make_coherent_synthetic();rp=refs()
        s=DualContinuousStudy(initial_envelope("synthetic",SESSION,p(0),rp[:3],5))
        self.assertTrue(s.start(a,b,SETTINGS,rp)["conditional_initial"])
        for t in (74000,90000,110000):
            r=step(s,rp,t);self.assertTrue(r["conditional_current"],r)
        self.assertTrue(s.prepare(p(110002),rp)["conditional_prepared"])
        r=step(s,rp,117950)
        self.assertEqual(r.get("diagnostic"),"MARKET_BOUNDARY_WAIT",r)
        self.assertFalse(r["conditional_current"]);self.assertEqual(r["needs"],[])
        self.assertTrue(s.active);self.assertFalse(s.current)
        self.assertTrue(all(o.prepared is None and not o.checkpoint_ready for o in s.workers))
        r=step(s,rp,118500)
        self.assertFalse(r["conditional_current"]);self.assertEqual(r["needs"],["period:1m"])
        self.assertEqual(r["diagnostic"],"MARKET_GAP")
        d=124000
        pkt=dict(session=SESSION,startWall=BASE,startElapsed=MONO,wall=BASE+d,elapsed=MONO+d,first=s.next,active=True,
                 admissionMode=MODE,frames=trade_only(updates(d)),updates=[dict(kind='period',name='1m',pair=pair('1m',120000,coherent_synthetic_bars))])
        r=s.step(pkt,p(d+1),rp);self.assertTrue(r["conditional_current"],r)
        self.assertTrue(s.prepare(p(d+2),rp)["conditional_prepared"])
        self.assertFalse(r["publish"])
    def test_unexplained_disagreement_remains_terminal(self):
        a,b=make_coherent_synthetic();rp=refs()
        s=DualContinuousStudy(initial_envelope("synthetic",SESSION,p(0),rp[:3],5))
        self.assertTrue(s.start(a,b,SETTINGS,rp)["conditional_initial"])
        for t in (74000,90000,110000):
            self.assertTrue(step(s,rp,t)["conditional_current"])
        original=s.workers[1].step
        def damaged(*a):
            r=original(*a);r["diagnostic"]="MARKET_QUOTE_FUTURE";return r
        s.workers[1].step=damaged
        r=step(s,rp,117950)
        self.assertFalse(s.active);self.assertFalse(r["publish"])
    def test_private_economics_strict(self):
        lo,hi=1000000,1000030
        a={'at':lo,'quote':{'time':999999,'price':'50000'},'limits':{'budget':'5'},'ticket':{'created':lo,'next_check':lo+2000,'available':900000,'contract':{'checked':900000,'foo':1},'evidence':{'1m':{'available':900000}},'risk':{'loss':'0.5'},'price':'50000','market_time':999999,'id':'same'}}
        b=copy.deepcopy(a);b['at']=hi;b['ticket']['created']=hi;b['ticket']['next_check']=hi+2000
        b['ticket']['available']=900030;b['ticket']['contract']['checked']=900030;b['ticket']['evidence']['1m']['available']=900030
        self.assertTrue(equal_private_economics(a,b,{(900000,900030)},(lo,hi)))
        for field,value in [('price','50001'),('id','different'),('market_time',1000000),('risk',{'loss':'1'})]:
            x=copy.deepcopy(b);x['ticket'][field]=value
            self.assertFalse(equal_private_economics(a,x,{(900000,900030)},(lo,hi)))
        self.assertFalse(equal_private_economics(a,b,set(),(lo,hi)))
if __name__=='__main__':unittest.main()
