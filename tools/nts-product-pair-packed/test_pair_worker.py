import copy,json,hashlib,unittest
from pathlib import Path
from product_private_pair_worker import exact_private_pair,WorkerPairInbox,identity,ProductPairWorkerStudy,dispatch_pair_product
from product_prior_worker import dispatch_product
from rolling_worker_protocol import SETTINGS
F=Path(__file__).parent.parent/'runtime-risk-proof'/'fixtures'/'native-journal-synthetic.json';src=F.read_bytes()
assert hashlib.sha256(src).hexdigest()=='782910de17d7d553e2e1deb6f099100cd7d7895fedcfa87583f551d16584c1de'
fixture=json.loads(src);assert fixture['kind']=='SYNTHETIC_TEST_ONLY_NEVER_TRADE'
K=identity(21,1,3,7); CB={'callback_verified':True,'ready':False,'publish':False}
def pair(c):
    at=c['at'];a=dict(at=at,ticket=copy.deepcopy(c['ticket']),limits=copy.deepcopy(c['limits']),quote={'symbol':'BTC-USDT','price':c['ticket']['price'],'time':c['ticket']['market_time']})
    b=copy.deepcopy(a);b['at']+=5;b['ticket']['created']+=5;b['ticket']['next_check']+=5;b['ticket']['contract']['checked']+=5
    st={(a['ticket']['contract']['checked'],b['ticket']['contract']['checked'])}
    r=[dict(ready=False,publish=False,independent_candidate=True,rehearsal=x) for x in (a,b)]
    return r,st,(at,at+5)
class Test(unittest.TestCase):
    def test_original_twelve_exact_raw_self_contained(self):
        for c in fixture['cases']:
            r,s,b=pair(c);raw=exact_private_pair(r,s,b);before=copy.deepcopy(r);r[0]['rehearsal']['ticket']['price']='bad'
            v=WorkerPairInbox();v.stage(K,raw);v.confirm(K,CB)
            self.assertEqual(json.loads(v.take(K)),[x['rehearsal'] for x in before]);self.assertRaises(ValueError,v.take,K)
        self.assertEqual(hashlib.sha256(F.read_bytes()).hexdigest(),hashlib.sha256(src).hexdigest())
    def test_denied_candidate_or_mutated_economics(self):
        for mutate in (lambda r:r[0].__setitem__('independent_candidate',False),lambda r:r[0].__setitem__('publish',True),lambda r:r[1]['rehearsal']['limits'].__setitem__('budget','9'),lambda r:r[1]['rehearsal']['ticket'].__setitem__('market_time',1),lambda r:r[1]['rehearsal']['ticket']['contract'].__setitem__('checked',1),lambda r:r[1]['rehearsal'].__setitem__('at',1)):
            r,s,b=pair(fixture['cases'][0]);mutate(r);self.assertRaises(ValueError,exact_private_pair,r,s,b)
    def test_callback_missing_wrong_or_duplicate_consumes(self):
        for cb,k in ((dict(CB,callback_verified=False),K),(CB,identity(22,1,3,7)),(dict(CB,extra=1),K)):
            v=WorkerPairInbox();v.stage(K,'[]');self.assertRaises(ValueError,v.confirm,k,cb);self.assertRaises(ValueError,v.take,K)
        v=WorkerPairInbox();v.stage(K,'[]');v.confirm(K,CB);self.assertRaises(ValueError,v.confirm,K,CB);self.assertRaises(ValueError,v.take,K)
        v=WorkerPairInbox();v.stage(K,'[]');self.assertRaises(ValueError,v.take,K);self.assertRaises(ValueError,v.confirm,K,CB)
    def test_cross_owner_and_revoke(self):
        for k in (identity(21,2,3,7),identity(21,1,4,7),identity(21,1,3,8)):
            v=WorkerPairInbox();v.stage(K,'[]');v.confirm(K,CB);self.assertRaises(ValueError,v.take,k);self.assertRaises(ValueError,v.take,K)
        v=WorkerPairInbox();v.stage(K,'[]');v.confirm(K,CB);v.revoke();self.assertRaises(ValueError,v.take,K)
    def test_no_dispatch_or_early_pair(self):
        s=ProductPairWorkerStudy();s.configure_explicit(json.dumps(SETTINGS),3,7)
        self.assertRaises(ValueError,s.detach_native_pair,*K)
        r=dispatch_product(s,'take_native_pair','{}',{})
        self.assertTrue(r['refused']);self.assertFalse(r['publish']);self.assertIsNone(s._pair_inbox.entry)
    def test_prospective_dispatch_early_and_no_public_pair(self):
        for raw in ('{}','{"serial":21,"session":1,"revision":3,"owner_generation":7}', '{"serial":21,"serial":21,"session":1,"revision":3,"owner_generation":7}'):
            s=ProductPairWorkerStudy()
            r=dispatch_pair_product(s,'configure_explicit',json.dumps(SETTINGS),{'revision':3,'owner_generation':7})
            self.assertTrue(r['profile_accepted'])
            r=dispatch_pair_product(s,'take_native_pair',raw,{})
            self.assertTrue(r['refused']);self.assertNotIn('pair_raw',r);self.assertTrue(s.closed)
if __name__=='__main__':unittest.main()
