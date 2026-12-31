"""Synthetic safety controls, not live evidence."""
import unittest
from projection_study import Point,Receipt
from fixed_envelope_study import FixedEnvelope
W=1798748500000;M=100000

def p(d):return Point(W+d,M+d)
def r(i,shift=800):
    d=i*16000
    return Receipt('g',str(i),M+d,W+d,W+d+shift,W+d+shift+100,M+d+3,W+d+3)
class FixedStudy(unittest.TestCase):
    def setUp(self):
        self.refs=[r(i) for i in range(6)]
        self.env=FixedEnvelope.open('g',7,p(33000),self.refs[:3])
    def test_constant_duration(self):
        a,b=self.env.at(p(33000));c,d=self.env.at(p(36500))
        self.assertEqual(c-a,3500);self.assertEqual(d-b,3500);self.assertEqual(b-a,300)
        self.assertTrue(self.env.verify(7,[p(33000),p(65000),p(80001)],self.refs))
    def test_reject_uncertified_or_stale(self):
        with self.assertRaises(ValueError):FixedEnvelope.open('g',7,p(32003),self.refs[:3])
        with self.assertRaises(ValueError):self.env.verify(7,[p(79001)],self.refs[:3])
    def test_reject_scope_and_clock(self):
        with self.assertRaises(ValueError):self.env.verify(8,[p(33000)],self.refs)
        with self.assertRaises(ValueError):self.env.verify(7,[Point(W+33011,M+33000),p(34000)],self.refs)
    def test_reject_escape_even_if_each_prior_overlaps(self):
        # Each renewal still overlaps its predecessor; gradual shift can
        # escape the fixed envelope, and must not silently create a new view.
        shifted=[r(0),r(1),r(2),r(3,860),r(4,920),r(5,980)]
        with self.assertRaises(ValueError):self.env.verify(7,[p(81000)],shifted)
if __name__=='__main__':unittest.main()
