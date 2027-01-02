import unittest
from analyze_fixed_origin import candidate,at,contained,same_minute
T=1798891200000
class TestFixed(unittest.TestCase):
 def test_const_origins_and_boundaries(self):
    f=dict(originWall=T,originElapsed=1000,low=T+370,high=T+500)
    g=candidate(f)
    self.assertEqual(at(g,3000),(T+2350,T+2520))
    self.assertTrue(contained(g,3000,T+2367,T+2499))
    self.assertFalse(contained(g,3000,T+2349,T+2499))
    # A broader conservative time domain may WITHHOLD more, never make
    # a minute-ambiguous old envelope certified. No actual earlier decisions.
    for i in range(60000):
     old=same_minute(f,1000+i,T//60000,1000+i,1000+i+10)
     new=same_minute(g,1000+i,T//60000,1000+i,1000+i+10)
     if new:self.assertTrue(old)
    self.assertTrue(same_minute(f,1000+59480,T//60000,1000+59480,1000+59490))
    self.assertFalse(same_minute(g,1000+59480,T//60000,1000+59480,1000+59490))
 def test_bad_width_shape(self):
    for f in [dict(originWall=T,originElapsed=1000,low=T,high=T+261),
              dict(originWall=T,originElapsed=1000,low=T-4990,high=T-4900),
              dict(originWall=T,originElapsed=True,low=T,high=T+90),
              dict(originWall=T,originElapsed=1000,low=T,high=T+90,foo=1)]:
      with self.subTest(f=f),self.assertRaises(ValueError):candidate(f)
if __name__=='__main__':unittest.main()
