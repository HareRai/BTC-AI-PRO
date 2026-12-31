"""Synthetic clock-coordinate controls only, cannot prove platform timing."""
import unittest
from web_monotonic_mapping_study import Sample,calibrate,calibrate_many,actual_worker_elapsed,observed_utc,two_phase_elapsed
W=1798750800000
# Synthetic web context relative time is 10 seconds behind native elapsed.
def sample(d,context='SYNTHETIC_ONLY',wall_offset=0,bracket=4000):
    return Sample(context,10000000+d,10000000+d+bracket,W+d//1000+wall_offset,W+d//1000+bracket//1000+wall_offset,d+2000,W+d//1000+2+wall_offset)
class WebMappingChecks(unittest.TestCase):
    def setUp(self):self.c='SYNTHETIC_ONLY';self.m=calibrate([sample(i*100000) for i in range(3)],self.c)
    def test_actual_callback_bound_synthetic(self):
        a=actual_worker_elapsed(self.m,self.c,302000,W+302,10300000,10304000,W+300,W+304)
        self.assertLessEqual(a[0],10302000);self.assertGreaterEqual(a[1],10302000)
        l,h=observed_utc(W-40,W+40,10000000,10290000,W+290,W+302,a)
        self.assertLessEqual(l,W+262);self.assertGreaterEqual(h,W+342)
    def test_context_or_stale_rejected(self):
        for context,perf in [('different',302000),(self.c,1),(self.c,50000000)]:
            with self.subTest(context=context,perf=perf),self.assertRaises(ValueError):actual_worker_elapsed(self.m,context,perf,W+302,10300000,10304000,W+300,W+304)
    def test_bad_bracket_wall_or_conflict(self):
        with self.assertRaises(ValueError):calibrate([sample(0),sample(100000,bracket=21000),sample(200000)],self.c)
        with self.assertRaises(ValueError):calibrate([sample(0),sample(100000,wall_offset=100),sample(200000)],self.c)
        with self.assertRaises(ValueError):actual_worker_elapsed(self.m,self.c,500000,W+302,10300000,10304000,W+300,W+304)
        with self.assertRaises(ValueError):actual_worker_elapsed(self.m,self.c,302000,W+400,10300000,10304000,W+300,W+304)
    def test_predeclared_wide_reject_only(self):
        # Synthetic fixed schedule, not real timing. Wide brackets contain
        # the same true mapping but grant no precision.
        samples=[sample(i*400000,bracket=4000 if i in (1,7,12) else 260000) for i in range(16)]
        m=calibrate_many(samples,self.c)
        self.assertEqual(m.anchor,samples[12])
        self.assertLessEqual(m.high-m.low,22000)
        with self.assertRaises(ValueError):calibrate_many([sample(i*400000,bracket=260000) for i in range(16)],self.c)
        bad=list(samples);bad[10]=sample(10*400000,wall_offset=100,bracket=260000)
        with self.assertRaises(ValueError):calibrate_many(bad,self.c)
    def test_original_deadlines(self):
        with self.assertRaises(ValueError):observed_utc(W-40,W+40,10000000,10290000,W+290,W+2000,(12290000,12290001))
        self.assertTrue(two_phase_elapsed((1000000,1000100),(8990000,9000000),W,W+7999))
        with self.assertRaises(ValueError):two_phase_elapsed((1000000,1000100),(8990000,9000001),W,W+7999)
if __name__=='__main__':unittest.main()
