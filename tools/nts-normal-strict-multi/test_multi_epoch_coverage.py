import unittest
from multi_epoch_coverage import Point,Outage,coverage

class Coverage(unittest.TestCase):
    def setUp(self):
        self.s=Point(1800000000000,1000);self.e=Point(self.s.wall+7205000,self.s.elapsed+7205000)
        self.cut=self.p(3605000)
        self.wire=Outage('WIRE_ENDED',self.p(3606000),self.p(4206000))
        self.natural=Outage('FIXED_ESCAPE',self.p(900100),self.p(1500200))
    def p(self,d):return Point(self.s.wall+d,self.s.elapsed+d)
    def minutes(self,outages):
        return [m for m in range((self.s.wall+59999)//60000,self.e.wall//60000) if not any(m*60000<o.fresh.wall and (m+1)*60000>o.end.wall for o in outages)]
    def test_wire_only(self):
        r=coverage(self.s,self.e,[self.wire],self.minutes([self.wire]),self.cut)
        self.assertTrue(r['wire_only_original_criterion']);self.assertFalse(r['actual_120m_reconnect'])
    def test_combined(self):
        a=[self.natural,self.wire];r=coverage(self.s,self.e,a,self.minutes(a),self.cut)
        self.assertFalse(r['wire_only_original_criterion']);self.assertGreater(len(r['outage_missing_minutes']['FIXED_ESCAPE']),0)
    def test_bad(self):
        a=[self.natural,self.wire];m=self.minutes(a)
        cases=[(self.s,self.p(7000000),a,m,self.cut),(self.s,self.e,a,m[1:],self.cut),(self.s,self.e,a,m+[m[-1]],self.cut),(self.s,self.e,[self.natural],m,self.cut),(self.s,self.e,[self.wire,self.natural],m,self.cut),(self.s,self.e,[self.wire,Outage('UNKNOWN',self.p(5000000),self.p(5600000))],m,self.cut),(self.s,self.e,a,m,self.p(3000000)),(self.s,self.e,[self.natural,Outage('WIRE_ENDED',self.p(3606000),self.p(3905000))],m,self.cut),(self.s,self.e,[Outage('FIXED_ESCAPE',self.p(100),self.p(4000000)),self.wire],m,self.cut),(self.s,self.e,a,m+[m[-1]+1000],self.cut),(self.s,self.e,a,m+[self.natural.end.wall//60000+1],self.cut)]
        for i,args in enumerate(cases):
            with self.subTest(i=i),self.assertRaises(ValueError):coverage(*args)
if __name__=='__main__':unittest.main()
