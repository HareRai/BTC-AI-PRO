import unittest
from types import SimpleNamespace as NS
from funding_boundary_wait import allowed_upper_needs
T=1798819200000
P={'1m','5m','15m','30m','1h','4h'}
N=['period:1m','period:4h','period:1h','period:30m','period:15m','period:5m','risk:premiumIndex']
def workers(f=T,other=None,stamp_a=T-69283,stamp_b=T-69151,lower=None,upper=None):
    a=NS(observation=NS(generation=1),risk=NS(observed={'premiumIndex':(1,stamp_a,{'nextFundingTime':f,'lastFundingRate':'0.0001'})}),refresh_needs=lambda t: [] if lower is None else lower)
    b=NS(observation=NS(generation=1),risk=NS(observed={'premiumIndex':(1,stamp_b,{'nextFundingTime':f if other is None else other,'lastFundingRate':'0.0001'})}),refresh_needs=lambda t:N if upper is None else upper)
    return a,b
class Checks(unittest.TestCase):
    def test_actual_exact_shape(self):self.assertTrue(allowed_upper_needs(workers(),(T-37,T+102),P,N))
    def test_previous_market_only(self):self.assertTrue(allowed_upper_needs(workers(),(T-37,T+102),P,N[:-1]))
    def test_no_periods(self):self.assertFalse(allowed_upper_needs(workers(),(T-37,T+102),set(),['risk:premiumIndex']))
    def test_late_future_funding(self):self.assertFalse(allowed_upper_needs(workers(T+60000),(T-37,T+102),P,N))
    def test_past_funding(self):self.assertFalse(allowed_upper_needs(workers(T-60000),(T-37,T+102),P,N))
    def test_unmatched_source(self):self.assertFalse(allowed_upper_needs(workers(other=T+60000),(T-37,T+102),P,N))
    def test_unknown_risk(self):self.assertFalse(allowed_upper_needs(workers(),(T-37,T+102),P,N[:-1]+['risk:fundingRate']))
    def test_duplicate_or_omitted(self):self.assertFalse(allowed_upper_needs(workers(),(T-37,T+102),P,N[:-2]+['risk:premiumIndex','risk:premiumIndex']))
    def test_stale_premium(self):self.assertFalse(allowed_upper_needs(workers(stamp_b=T-1000000),(T-37,T+102),P,N))
    def test_future_stamp(self):self.assertFalse(allowed_upper_needs(workers(stamp_a=T+500),(T-37,T+102),P,N))
    def test_lower_due(self):self.assertFalse(allowed_upper_needs(workers(lower=['risk:premiumIndex']),(T-37,T+102),P,N))
    def test_upper_not_exact(self):self.assertFalse(allowed_upper_needs(workers(upper=N[:-1]),(T-37,T+102),P,N))
    def test_wrong_generation(self):
        a,b=workers();b.observation.generation=2
        self.assertFalse(allowed_upper_needs((a,b),(T-37,T+102),P,N))
if __name__=='__main__':unittest.main()
