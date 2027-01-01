"""Synthetic additional 4h floor only; no later true closed pair claimed."""
import unittest
from dual_continuous_study import require_research_4h_floor
T=1800000000000 # 4h aligned UTC
class Envelope:
    def __init__(self,lo,hi):self.lo=lo;self.hi=hi
    def at(self,p):return p.wall+self.lo,p.wall+self.hi

def updates(phase):return [{'kind':'period','name':'4h','pair':[{'requested':T+phase,'requestedElapsed':phase,'end':T},{}]}]
class FourHourFloor(unittest.TestCase):
    def test_early_and_boundary(self):
        for phase in (0,9004,12505,21999):
            with self.assertRaises(ValueError):require_research_4h_floor(updates(phase),Envelope(500,650))
        require_research_4h_floor(updates(22000),Envelope(0,100))
    def test_certified_lower_earlier(self):
        with self.assertRaises(ValueError):require_research_4h_floor(updates(22000),Envelope(-1,100))
        require_research_4h_floor(updates(22001),Envelope(-1,100))
    def test_closed_boundary_or_other_period(self):
        with self.assertRaises(ValueError):require_research_4h_floor(updates(14399999),Envelope(1,100))
        u=updates(0);u[0]['name']='1m';require_research_4h_floor(u,Envelope(0,100))
if __name__=='__main__':unittest.main()
