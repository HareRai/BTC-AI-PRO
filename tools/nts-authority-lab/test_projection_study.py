import unittest
from dataclasses import replace
from projection_study import *
W=1798744500000;M=100000

def receipts():
    return [Receipt('g',str(i),M+16000*i,W+16000*i,W+16000*i+350,W+16000*i+420) for i in range(9)]

def points():return [Point(W+32000+1000*i,M+32000+1000*i) for i in range(95)]
class ProjectionStudy(unittest.TestCase):
    def test_hull_contains_each_prior_interval(self):
        r=receipts();p=points();h=build_hull(p,r,'g')
        for q in p:
            b=[i.at(q.elapsed) for i in r[2:] if 0<=q.elapsed-i.elapsed<=45000]
            lo,hi=h.bounds(q);self.assertLessEqual(lo,b[-1][0]);self.assertGreaterEqual(hi,b[-1][1])
        self.assertEqual(h.bounds(p[-1])[0]-h.bounds(p[0])[0],94000)
    def test_three_at_renewal_not_stale_narrowing(self):
        p=Point(W+47000,M+47000);r=receipts()
        self.assertEqual(len([x for x in r if 0<=p.elapsed-x.elapsed<=45000]),2)
        h=build_hull([p],r,'g');lo,hi=h.bounds(p);a,b=r[2].at(p.elapsed)
        self.assertEqual((lo,hi),(a,b))
    def test_renewal_lost_corroboration(self):
        r=receipts();r[3]=replace(r[3],elapsed=M+64000,wall=W+64000,low=W+64350,high=W+64420)
        with self.assertRaises(ValueError):build_hull(points(),r[:4],'g')
    def test_no_future(self):
        with self.assertRaises(ValueError):build_hull([Point(W+31999,M+31999)],receipts(),'g')
    def test_expired_or_missing(self):
        with self.assertRaises(ValueError):build_hull(points(),receipts()[:3],'g')
    def test_session_replay(self):
        for change in ({'generation':'bad'},{'uid':'0'}):
            r=receipts();r[1]=replace(r[1],**change)
            with self.assertRaises(ValueError):build_hull(points(),r,'g')
    def test_raw_order_and_discontinuity(self):
        p=points();p[3]=replace(p[3],wall=p[3].wall+11)
        with self.assertRaises(ValueError):build_hull(p,receipts(),'g')
        p=points();p[3],p[4]=p[4],p[3]
        with self.assertRaises(ValueError):build_hull(p,receipts(),'g')
    def test_original_95s_deadline(self):
        p=points();p.append(Point(p[0].wall+95000,p[0].elapsed+95000))
        with self.assertRaises(ValueError):build_hull(p,receipts(),'g')
    def test_reference_contradiction(self):
        r=receipts();r[5]=replace(r[5],low=r[5].low+100,high=r[5].high+100)
        with self.assertRaises(ValueError):build_hull(points(),r,'g')
    def test_bounds(self):
        p=points();h=build_hull(p,receipts(),'g');lo,hi=h.bounds(p[0]);validate_event(h,p[0],lo,hi-lo)
        with self.assertRaises(ValueError):validate_event(h,p[0],lo+1,30000)
        with self.assertRaises(ValueError):validate_event(h,p[0],lo-1,hi-lo)
        with self.assertRaises(ValueError):validate_settlement(h,p[0],lo+1)
        with self.assertRaises(ValueError):h.bounds(Point(0,0))
if __name__=='__main__':unittest.main()
