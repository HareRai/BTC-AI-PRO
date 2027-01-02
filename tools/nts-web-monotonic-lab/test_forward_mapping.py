import unittest
from web_monotonic_mapping_study import *
class ForwardMapping(unittest.TestCase):
    def test_prior_no_callback_narrowing(self):
        w=1700000000000
        s=Sample("worker",1000000,1004000,w,w+4,100000,w+2)
        m=Mapping(s.context,s,*s.bounds())
        prior=prior_worker_elapsed(m,"worker",102000,w+4,1004000,w+4)
        self.assertEqual(prior,(1004000,1008001))
        self.assertTrue(verify_worker_callback(m,"worker",102000,w+4,1004000,1005000,w+4,w+5,prior))
        self.assertRaises(ValueError,verify_worker_callback,m,"worker",102000,w+4,1004000,1005000,w+4,w+5,(1004000,1005000))
    def test_reject_expired_future_wrong_context(self):
        w=1700000000000
        s=Sample("worker",1000000,1004000,w,w+4,100000,w+2)
        m=Mapping(s.context,s,*s.bounds())
        for context,perf,before,wall in [("wrong",102000,1004000,w+4),("worker",100001,999999,w),("worker",45100001,46000000,w+45000)]:
            self.assertRaises(ValueError,prior_worker_elapsed,m,context,perf,wall,before,wall)
if __name__=="__main__":unittest.main()
