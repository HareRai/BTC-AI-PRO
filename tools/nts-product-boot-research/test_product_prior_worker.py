"""New local tests, no real user data, no actual product Android runtime."""
import json,unittest
from product_prior_worker import ProductWorkerStudy,dispatch_product
from rolling_worker_protocol import SETTINGS
from dual_display_contract import compared_explanation

def configured():
    s=ProductWorkerStudy()
    v=dispatch_product(s,'configure_explicit',json.dumps(SETTINGS),{'revision':2,'owner_generation':3})
    assert v=={'profile_accepted':True,'ready':False,'publish':False}
    return s

class WorkerTests(unittest.TestCase):
    def test_explicit_original_fields_no_fallback(self):
        s=configured()
        self.assertIsNotNone(s._profile)
        self.assertIsNone(s.dual)
        self.assertFalse(s.closed)
        for bad in ('{}','{"capital":"123","capital":"456"}','{"capital":NaN}'):
            x=ProductWorkerStudy()
            r=dispatch_product(x,'configure_explicit',bad,{'revision':2,'owner_generation':3})
            self.assertTrue(r['refused']);self.assertIsNone(x._profile);self.assertEqual(r['reason'],'product worker refused')
    def test_product_base_has_no_synthetic_profile(self):
        import product_rolling_worker_base as base
        self.assertFalse(hasattr(base,'SETTINGS'))
        self.assertNotIn('SETTINGS=',__import__('inspect').getsource(base))
        self.assertNotIn('20000',__import__('inspect').getsource(base))
    def test_second_profile_cancel_and_no_private_input_in_error(self):
        s=configured()
        r=dispatch_product(s,'configure_explicit','{"secret":"never echo"}',{'revision':2,'owner_generation':3})
        self.assertTrue(r['refused']);self.assertNotIn('secret',str(r));self.assertIsNone(s._profile)
    def test_before_profile_market_refused(self):
        s=ProductWorkerStudy();r=dispatch_product(s,'initial','{}',{})
        self.assertTrue(r['refused']);self.assertTrue(s.closed)
    def test_malformed_revision_refused(self):
        for rev in (True,-1,2**53):
            s=ProductWorkerStudy();r=dispatch_product(s,'configure_explicit',json.dumps(SETTINGS),{'revision':rev,'owner_generation':3})
            self.assertTrue(r['refused'])
    def test_early_or_unknown_view_no_readiness(self):
        s=configured();r=dispatch_product(s,'take_frozen','{"serial":1,"session":1,"revision":2,"owner_generation":3}',{})
        self.assertTrue(r['refused']);self.assertFalse(r['ready']);self.assertFalse(r['publish'])
    def test_revoke_clears_profile(self):
        s=configured();r=dispatch_product(s,'revoke','{}',{})
        self.assertTrue(r['refused']);self.assertTrue(s.closed);self.assertIsNone(s._profile)
    def test_positive_explanation_still_requires_actual_native_rollback(self):
        a=1800000010000
        v={'at':a+100,'as_of':a,'reason':'候选通过独立校验，尚未发布','periods':[1]*8,'families':[1]*6}
        self.assertIsNone(compared_explanation([v,v],(a,a),(a+100,a+100),a//60000,completed=True,candidate=True,rollback_agreed=False))

if __name__=='__main__':unittest.main()
