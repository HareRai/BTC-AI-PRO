import unittest
from audit_normal_strict_multi import parse

class Grammar(unittest.TestCase):
    s=['source_plan_seen','fresh_owner_claimed','epoch_current'];w=['cut_request','actual_network_lost','wire_plan_seen','actual_network_restored','fresh_owner_claimed','epoch_current'];a=['epoch_current'];z=['study_end','final_cleanup']
    def decode(self,seq):return parse([{'event':e} for e in seq])
    def test_wire_only(self):
        c,t,_,_=self.decode(self.a+self.w+self.z);self.assertEqual(2,len(c));self.assertEqual(['WIRE_ENDED'],[x['kind'] for x in t])
    def test_natural_before_and_after(self):
        for seq,expect in ((self.a+self.s+self.w+self.z,['FIXED_ESCAPE','WIRE_ENDED']),(self.a+self.w+self.s+self.z,['WIRE_ENDED','FIXED_ESCAPE'])):
            with self.subTest(expect=expect):
                c,t,_,_=self.decode(seq);self.assertEqual(3,len(c));self.assertEqual(expect,[x['kind'] for x in t])
    def test_reject(self):
        cases=[self.a+self.s+self.z,self.a+self.w+self.w+self.z,self.a+self.s+self.w+self.s+self.z,self.a+self.w[:1]+self.w[2:]+self.z,self.a+self.w[:-1]+self.z,self.a+self.w+self.z[::-1],self.a+self.w+self.z+['extra'],self.a+self.s[:1]+self.w+self.z,[],self.a+self.w+self.z[:-1]]
        for i,x in enumerate(cases):
            with self.subTest(i=i),self.assertRaises(ValueError):self.decode(x)
if __name__=='__main__':unittest.main()
