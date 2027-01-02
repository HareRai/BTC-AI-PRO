import unittest
from guest_network_preflight import observe
D='Active default network: 100\nNetworkAgentInfo{network{100} InterfaceName: wlan0 caps: INTERNET&VALIDATED}\n'
R='162.159.200.1 via 10.0.2.2 dev wlan0 src 10.0.2.16 uid 2000'
class GuestPreflight(unittest.TestCase):
    def test_default_route(self): self.assertEqual(observe(D,R),('100','wlan0','10.0.2.16'))
    def test_route_cache_annotation(self):
        self.assertEqual(observe(D,R+'\n    cache \n'),('100','wlan0','10.0.2.16'))
        self.assertEqual(observe(D,R+'\n    cache mtu 1500 \n'),('100','wlan0','10.0.2.16'))
        self.assertIsNone(observe(D,R+'\n    cache mtu 1500 garbage'))
        self.assertIsNone(observe(D,R+'\n    unreachable'))
        self.assertIsNone(observe(D,R.replace('wlan0','eth0')))
    def test_wrong_agent(self): self.assertIsNone(observe(D.replace('network{100}','network{101}'),R))
    def test_capabilities(self):
        for c in ('NOT_VALIDATED','CAPTIVE_PORTAL','NO_INTERNET'):
            self.assertIsNone(observe(D.replace('VALIDATED',c),R))
    def test_unreachable(self):self.assertIsNone(observe(D,'RTNETLINK answers: Network is unreachable'))
    def test_no_default(self):self.assertIsNone(observe(D.replace('100\n','none\n'),R))
    def test_ambiguous(self):self.assertIsNone(observe(D+D.splitlines()[1]+'\n',R))
if __name__=='__main__':unittest.main()
