"""Offline exact classifier controls on AST extracted from the candidate.
No market simulation, no claim of real resume. Original branch still refuses
every unproved disagreement."""
import ast,copy,pathlib,types,unittest
from risk_inputs import FIELDS
from dual_continuous_study import STEPS,boundary

class TestPremiumLeadWait(unittest.TestCase):
    def setUp(self):
        tree=ast.parse(pathlib.Path(__import__('dual_continuous_study').__file__).read_text())
        guards=[n.test for n in ast.walk(tree) if isinstance(n,ast.If) and 'risk:premiumIndex' in ast.unparse(n.test) and 'exact_pair' in ast.unparse(n.test)]
        self.assertEqual(len(guards),1)
        self.guard=compile(ast.Expression(guards[0]),'<exact patched guard>','eval')
        self.lo,self.hi=1798846935382,1798846935480
        self.stamp1,self.stamp2=1798846835385,1798846835480
        self.premium={'nextFundingTime':1798848000000,'markPrice':'47210.1'}
        self.latest={k:boundary(k,self.lo) for k in STEPS}
        self.p=(1,self.stamp1,dict(self.premium));self.z=(1,self.stamp2,dict(self.premium))
        self.ready=dict(ready=True,reason='same-session rolling observation',publish=False,frame_count=4568,periods=len(STEPS),needs=[],diagnostic='READY')
        self.a=copy.deepcopy(self.ready);self.b=dict(self.ready,needs=['risk:premiumIndex'])
        self.left=types.SimpleNamespace(observation=types.SimpleNamespace(generation=1,latest=dict(self.latest)),refresh_needs=lambda _:[])
        self.right=types.SimpleNamespace(observation=types.SimpleNamespace(generation=1,latest=dict(self.latest)),refresh_needs=lambda _:['risk:premiumIndex'])
        self.obj=types.SimpleNamespace(workers=[self.left,self.right],env=types.SimpleNamespace(exact_pair=lambda a,b: (a,b)==(self.stamp1,self.stamp2)))
    def check(self):
        return eval(self.guard,{'FIELDS':FIELDS,'STEPS':STEPS,'boundary':boundary,'a':self.a,'b':self.b,'ready':self.ready,'p':self.p,'z':self.z,'lo':self.lo,'hi':self.hi,'self':self.obj})
    def test_exact_prefetch(self): self.assertTrue(self.check())
    def test_market_not_ready(self): self.b['ready']=False;self.assertFalse(self.check())
    def test_other_risk(self): self.b['needs']=['risk:contracts'];self.assertFalse(self.check())
    def test_extra_need(self): self.b['needs'].append('risk:fundingRate');self.assertFalse(self.check())
    def test_generation(self): self.z=(2,self.stamp2,self.premium);self.assertFalse(self.check())
    def test_different_premium(self): self.z=(1,self.stamp2,dict(self.premium,markPrice='1'));self.assertFalse(self.check())
    def test_funding_due(self):
        v=dict(self.premium,nextFundingTime=self.hi);self.p=(1,self.stamp1,v);self.z=(1,self.stamp2,v);self.assertFalse(self.check())
    def test_no_exact_pair(self): self.obj.env.exact_pair=lambda a,b:False;self.assertFalse(self.check())
    def test_early_not_due(self): self.hi-=1;self.assertFalse(self.check())
    def test_both_due(self): self.lo+=3;self.assertFalse(self.check())
    def test_old_kline(self): self.right.observation.latest['1m']-=60000;self.assertFalse(self.check())
    def test_original_disagrees(self): self.right.refresh_needs=lambda _:[];self.assertFalse(self.check())
    def test_true_expired(self): self.hi=self.stamp1+FIELDS['premiumIndex']+1;self.assertFalse(self.check())
    def test_reverse(self): self.a,self.b=self.b,self.a;self.assertFalse(self.check())
    def test_publication(self): self.a['publish']=True;self.assertFalse(self.check())
if __name__=='__main__':unittest.main()
