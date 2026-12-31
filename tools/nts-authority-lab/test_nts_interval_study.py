import unittest
from dataclasses import replace
from nts_interval_study import ConditionalSample, conditional_interval, combine
from interval_study import market_bounds, closed_boundaries, funding_boundary
W=1798760000000; M=100000

def sample(i=0):
    m=M+i*3700; w=W+i*3700
    uid=f'{i+1:064x}'
    return ConditionalSample('g1',uid,uid,'time.cloudflare.com',True,0,2,m,m+100,w,w+100,
           w+730,w+740,w+500,20,5,1)

class NTSInterval(unittest.TestCase):
    def s(self, **kw):return conditional_interval(replace(sample(),**kw),'g1',set())
    def test_asymmetric_path_enclosure(self):
        i=self.s();self.assertLessEqual(i.low,W+740);self.assertGreaterEqual(i.high,W+830)
        self.assertLessEqual(i.high-i.low,300)
    def test_authentication(self):
        for kwargs in ({'authenticated':False},{'origin':'elsewhere'},{'returned_uid':'f'*64},{'generation':'g2'}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):self.s(**kwargs)
    def test_replay(self):
        with self.assertRaises(ValueError):conditional_interval(sample(),'g1',{sample().uid})
    def test_unsynchronized(self):
        for kw in ({'leap':3},{'leap':1},{'stratum':0},{'stratum':16}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.s(**kw)
    def test_uncertainty(self):
        for kw in ({'root_dispersion_ms':200},{'root_delay_ms':-1},{'precision_ms':True}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.s(**kw)
    def test_processing_and_clock(self):
        for kw in ({'transmit_ms':W+1000},{'w1':W+110},{'m1':M+301},{'reference_ms':W+731}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.s(**kw)
    def test_combine(self):
        a=combine([sample(i) for i in range(5)],'g1');self.assertLessEqual(a.high-a.low,300)
        with self.assertRaises(ValueError):a.at(a.anchor+45001)
    def test_conflict(self):
        a=[sample(i) for i in range(5)];a[-1]=replace(a[-1],receive_ms=a[-1].receive_ms+600,transmit_ms=a[-1].transmit_ms+600)
        with self.assertRaises(ValueError):combine(a,'g1')
    def test_double_endpoint(self):
        i=self.s()
        with self.assertRaises(ValueError):market_bounds(i.low,i.high,i.low+1,30000)
        market_bounds(i.low,i.high,i.low,i.high-i.low)
        with self.assertRaises(ValueError):market_bounds(i.low,i.high,i.low-1,i.high-i.low)
        with self.assertRaises(ValueError):closed_boundaries(1798760039999,1798760040000)
        with self.assertRaises(ValueError):funding_boundary(i.low,i.high,i.low+1)

if __name__=='__main__':unittest.main()
