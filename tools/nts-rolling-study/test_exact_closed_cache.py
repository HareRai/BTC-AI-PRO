"""Synthetic exact-cache original engine equivalence, mutation and rebuild
controls. No internet, strategy publication, or actual Android result."""
import copy,unittest
from app.analysis import service as svc
from app.analysis.history import decode,validate
from exact_closed_cache import ExactHitCache,new_engine,counters
from dual_continuous_study import DualContinuousStudy,initial_envelope
from test_dual_continuous_study import make_coherent_synthetic,refs,p,step,SESSION,SETTINGS

class CacheControls(unittest.TestCase):
    def test_exact_original_two_phase_state(self):
        a,b=make_coherent_synthetic();rp=refs();proof=initial_envelope("synthetic",SESSION,p(0),rp[:3],5)
        results=[];prepared=[]
        for cached in (False,True):
            s=DualContinuousStudy(proof,exact_closed_cache=cached)
            r=s.start(copy.deepcopy(a),copy.deepcopy(b),SETTINGS,rp)
            self.assertTrue(r['conditional_initial'])
            if cached:self.assertTrue(r['conditional_exact_cache_warm'])
            self.assertTrue(step(s,rp,74000)['conditional_current'])
            r=s.prepare(p(74002),rp);self.assertTrue(r['conditional_prepared'])
            if cached:self.assertEqual(r['exact_cache_metrics'],[dict(hits=8,rebuilds=0,appends=0,errors=0)]*2)
            prepared.append([copy.deepcopy(x.prepared) for x in s.workers])
            self.assertTrue(step(s,rp,74100)['conditional_current'])
            results.append(s.finalize(p(74102),rp));s.close('synthetic complete')
            self.assertEqual(s.engines,[])
        self.assertEqual(prepared[0],prepared[1]);self.assertEqual(results[0],results[1])
        self.assertTrue(results[0]['conditional_decision_completed']);self.assertFalse(results[0]['publish'])
    def test_exact_hit_mutation_isolation_and_changed_input_cold_rebuild(self):
        a,b=make_coherent_synthetic();rp=refs();s=DualContinuousStudy(initial_envelope("synthetic",SESSION,p(0),rp[:3],5))
        self.assertTrue(s.start(a,b,SETTINGS,rp)['conditional_initial']);w=s.workers[0]
        with w._clock(s.env.at(s.cutoff)[0]):captured=w.observation.capture(w.observation.generation)
        rows=decode(captured['records']['1m']);validate('1m',rows,captured['at'])
        anchors={}
        for k,name in [('1d','前日'),('1w','前周')]:anchors[name]=decode(captured['records'][k])[-1]
        engine=new_engine();cache=engine.cache
        cold1,series1=cache.get('1m',rows,engine.p,anchors)
        expected=copy.deepcopy(cold1);expected_points=copy.deepcopy(series1.points)
        cold1['analysis_validity']=not cold1['analysis_validity'];series1.points[0]['_test_mutation']=True
        same,series2=cache.get('1m',copy.deepcopy(rows),engine.p,copy.deepcopy(anchors))
        self.assertEqual(same,expected);self.assertEqual(series2.points,expected_points)
        self.assertEqual(counters(engine),dict(hits=1,rebuilds=1,appends=0,errors=0))
        changed=copy.deepcopy(rows);changed[-1]['volume']=str(float(changed[-1]['volume'])+1)
        fresh,fs=cache.get('1m',changed,engine.p,anchors)
        reference,rs=svc.Cache().get('1m',changed,engine.p,anchors)
        self.assertEqual(fresh,reference);self.assertEqual(fs.points,rs.points)
        self.assertEqual(counters(engine),dict(hits=1,rebuilds=2,appends=0,errors=0))
        anchors_changed=copy.deepcopy(anchors);anchors_changed['前日']['volume']=str(float(anchors_changed['前日']['volume'])+1)
        fresh,fs=cache.get('1m',changed,engine.p,anchors_changed)
        reference,rs=svc.Cache().get('1m',changed,engine.p,anchors_changed)
        self.assertEqual(fresh,reference);self.assertEqual(fs.points,rs.points)
        self.assertEqual(counters(engine),dict(hits=1,rebuilds=3,appends=0,errors=0))
        # The ORIGINAL canonical input hash must corroborate full deep
        # equality; a damaged cache entry never becomes a hit.
        engine.cache.entries['1m'][4]['input_hash']='0'*64
        cold,cs=cache.get('1m',changed,engine.p,anchors_changed)
        self.assertEqual(cold,reference);self.assertEqual(cs.points,rs.points)
        self.assertEqual(counters(engine),dict(hits=1,rebuilds=4,appends=0,errors=0))
if __name__=='__main__':unittest.main()
