"""Synthetic immutable point tests only, not actual clock/market."""
import unittest
from projection_study import Point,Receipt
from dual_continuous_study import initial_envelope
from prior_point_envelope import PriorPointEnvelope
BASE=1800000000000;MONO=100000

def p(d):return Point(BASE+d,MONO+d)
def refs():return [Receipt('synthetic',str(i),MONO+i*16000,BASE+i*16000,BASE+i*16000+40,BASE+i*16000+60,MONO+i*16000+1,BASE+i*16000+1) for i in range(-3,7)]
class Controls(unittest.TestCase):
    def setup(self):
        r=refs();e=initial_envelope('synthetic',1,p(0),r[:3],20);return PriorPointEnvelope(e),r
    def test_point_prior_only_and_immutable(self):
        e,r=self.setup();e.verify(1,[p(0),p(1000)],r[:4]);o=e.at(p(0));b=e.at(p(1000))
        e.verify(1,[p(1000),p(17500)],r[:5]);self.assertEqual(e.at(p(0)),o);self.assertEqual(e.at(p(1000)),b);self.assertLessEqual(e.fixed.at(p(17500))[0],e.at(p(17500))[0]);self.assertLessEqual(e.at(p(17500))[1],e.fixed.at(p(17500))[1])
    def test_unverified_point_and_owner(self):
        e,r=self.setup();e.verify(1,[p(0)],r[:4]);self.assertRaises(ValueError,e.at,p(100));self.assertRaises(ValueError,e.verify,2,[p(0)],r[:4]);self.assertTrue(e.revoked);self.assertRaises(ValueError,e.at,p(0))
    def test_no_ref_expiry_or_extrapolated_point(self):
        e,r=self.setup();e.verify(1,[p(0)],r[:4]);self.assertRaises(ValueError,e.verify,1,[p(46000)],r[:4]);self.assertTrue(e.revoked)
    def test_bounded_point_capacity(self):
        e,r=self.setup();e.CAP=2;e.verify(1,[p(0),p(1)],r[:4]);self.assertRaises(ValueError,e.verify,1,[p(2)],r[:4]);self.assertTrue(e.revoked)
    def test_changed_earlier_evidence_refused(self):
        e,r=self.setup();e.verify(1,[p(0),p(1000)],r[:4]);q=list(r[:4]);x=q[-1];q[-1]=Receipt(x.generation,x.uid,x.elapsed,x.wall,x.low+1,x.high+1,x.delivered,x.delivered_wall);self.assertRaises(ValueError,e.verify,1,[p(1000)],q);self.assertTrue(e.revoked)
    def test_worker_range_no_later_narrowing(self):
        e,r=self.setup();q=list(r);x=q[4]
        q[4]=Receipt(x.generation,x.uid,x.elapsed,x.wall,x.low+7,x.high-5,x.delivered,x.delivered_wall)
        lo,hi=Point(BASE+16003,MONO+16000),Point(BASE+16003,MONO+16006)
        e.verify(1,[p(0),lo,hi],q[:5]);b=e.observed_range(lo,hi,q[:5])
        self.assertLessEqual(b[0],e.at(lo)[0]);self.assertGreaterEqual(b[1],e.at(hi)[1])
        # The prior source alone, without new delivery, gives the same or
        # narrower upper bound than the conservative combined range.
        from projection_study import build_hull
        old=build_hull([lo,hi],q[:4],'synthetic')
        self.assertGreaterEqual(b[1],old.bounds(hi)[1])
    def test_hypothetical_11ms_span_same_wall_is_not_raw_clock_step(self):
        e,r=self.setup();base=p(17490);lo=Point(BASE+17505,MONO+17500);hi=Point(lo.wall,MONO+17511)
        e.verify(1,[p(0),base,lo,hi],r[:5])
        from projection_study import build_hull
        # Old combined raw-point API properly rejects a chronological
        # raw-wall discontinuity; original worker check treats these as
        # hypotheses around one real observation, both each <=10ms.
        self.assertRaises(ValueError,build_hull,[lo,hi],r[:5],'synthetic')
        q=e.observed_range(lo,hi,r[:5])
        self.assertLessEqual(q[0],e.at(lo)[0]);self.assertGreaterEqual(q[1],e.at(hi)[1])
        self.assertRaises(ValueError,e.observed_range,hi,lo,r[:5])
    def test_observed_range_legacy_union_unchanged(self):
        e,r=self.setup();lo=p(17500);hi=Point(lo.wall,lo.elapsed+5)
        e.verify(1,[p(0),lo,hi],r[:5])
        from projection_study import build_hull
        prior=[x for x in r[:5] if x.available(lo)]
        h=build_hull([lo,hi],prior,'synthetic')
        old=(min(h.bounds(lo)[0],e.at(lo)[0]),max(h.bounds(hi)[1],e.at(hi)[1]))
        self.assertEqual(e.observed_range(lo,hi,r[:5]),old)
    def test_cross_age_refuses_diagonal_false_accept(self):
        from prior_dual_guard import worst_age
        a,b=(1000,1100),(2000,2100)
        self.assertLessEqual(b[0]-a[0],1000);self.assertLessEqual(b[1]-a[1],1000)
        self.assertRaises(ValueError,worst_age,b,a,1000)
        worst_age(b,a,1100)
if __name__=='__main__':unittest.main()
