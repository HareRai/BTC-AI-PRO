import copy,unittest
from dual_display_contract import compared_explanation
class Contract(unittest.TestCase):
    def setUp(self):
        self.p=(1800000001000,1800000001100);self.f=(1800000002000,1800000002100)
        self.v=[dict(at=self.f[i],as_of=self.p[i],reason='无合格候选或风控拒绝',periods=[0]*8,families=[2]*6) for i in range(2)]
        self.kw=dict(completed=True,candidate=False,rollback_agreed=False)
    def call(self,**kw):
        return compared_explanation(self.v,self.p,self.f,self.p[0]//60000,**(self.kw|kw))
    def test_same_original_explanation(self):
        v=self.call();self.assertEqual(v['decision_interval'],list(self.f));self.assertFalse(v['publish']);self.assertFalse(v['current'])
        v['periods'][0]=1;self.assertEqual(self.v[0]['periods'][0],0)
    def test_different_economics_or_explanation(self):
        for k,change in [('reason','独立风控验证未通过'),('periods',[1]*8),('families',[1]*6),('at',self.f[1]-1),('as_of',self.p[1]-1)]:
            original=copy.deepcopy(self.v);self.v[1][k]=change;self.assertIsNone(self.call());self.v=original
    def test_no_extra_private_or_unknown_fields(self):
        self.v[0]['ticket']={};self.assertIsNone(self.call())
    def test_no_incomplete_or_unrehearsed_candidate(self):
        self.assertIsNone(self.call(completed=False));self.assertIsNone(self.call(candidate=True));self.assertIsNotNone(self.call(candidate=True,rollback_agreed=True))
    def test_conservative_max_age(self):
        self.f=(self.p[0]+7950,self.p[0]+8050)
        for i in range(2):self.v[i]['at']=self.f[i]
        self.assertIsNone(self.call()) # both paired ages < 8s, but full interval is not
    def test_boundary_or_bad_types(self):
        self.f=(self.p[0]+59000,self.p[0]+59100)
        for i in range(2):self.v[i]['at']=self.f[i]
        self.assertIsNone(self.call())
        self.setUp();self.v[0]['families'][0]=True;self.assertIsNone(self.call())
    def test_single_endpoint_or_reversed_not_accepted(self):
        self.v=self.v[:1];self.assertIsNone(self.call());self.setUp();self.p=self.p[::-1];self.assertIsNone(self.call())
if __name__=='__main__':unittest.main()
