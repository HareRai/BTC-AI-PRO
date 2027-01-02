import unittest
from prior_minute_receipt import verify_minute
BASE=1800000000000; M=100000
class NativeWorkerMinuteChecks(unittest.TestCase):
    def good(self,**kw):
        x=dict(minute=BASE//60000,wall=BASE+15000,elapsed=M,fixed=(BASE+14940,BASE+15070),
               point=(BASE+14955,BASE+15052),worker=(BASE+14965,BASE+15067),
               prior=[100010000,100021000],worker_wall=BASE+15015)
        x.update(kw);return verify_minute(**x)
    def test_genuine_enclosing_fixed_and_prior(self):self.assertTrue(self.good())
    def test_native_fixed_uncertain_minute_even_worker_narrow(self):
        self.assertRaises(ValueError,self.good,wall=BASE+59980,fixed=(BASE+59920,BASE+60040),
                          point=(BASE+59935,BASE+59975),worker=(BASE+59945,BASE+60000),worker_wall=BASE+59995)
    def test_hypothesis_escape(self):self.assertRaises(ValueError,self.good,worker=(BASE+14949,BASE+15067))
    def test_raw_cutoff_corruption(self):self.assertRaises(ValueError,self.good,worker_wall=BASE+15000)
    def test_original_2s_deadline(self):self.assertRaises(ValueError,self.good,prior=[102000000,102001000],worker_wall=BASE+17000)
    def test_original_point_outside_fixed(self):self.assertRaises(ValueError,self.good,point=(BASE+14939,BASE+15052))
if __name__=='__main__':unittest.main()
