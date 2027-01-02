import unittest
from audit_refresh_order import order
from wait_target_4h import T
class Controls(unittest.TestCase):
    def test_same_set_and_floor(self):
        a=['period:4h','period:1h','period:30m','period:5m','risk:premiumIndex']
        b=order(a,T+6000,T+5900,T+6100);self.assertEqual(b,['period:1h','period:4h','period:30m','period:5m','risk:premiumIndex']);self.assertEqual(sorted(a),sorted(b))
        self.assertEqual(order(a,T+22001,T+22000,T+22100),a)
        self.assertEqual(order(a,T+22001,T+21999,T+22100)[0],'period:1h')
    def test_no_manufactured_need_or_straddling(self):
        for a in (['period:4h','risk:premiumIndex'],['period:1m','period:4h'],['period:4h']):self.assertEqual(order(a,T+6000,T+5900,T+6100),a)
        a=['period:4h','period:5m'];self.assertEqual(order(a,T+10,T-10,T+100),a)
