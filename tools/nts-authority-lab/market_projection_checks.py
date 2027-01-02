"""Synthetic market controls through the exact packed original parser.
This file is not part of the time-only default pytest discovery and cannot
establish real market acceptance. Run with original packed risk runtime.
"""
from copy import deepcopy
import json,unittest
from projection_study import Receipt
from market_projection_study import assess,digest,prefix
from check_dual_observation import packet


def fixture():
    p,r=packet();s,m=p['startWall'],p['startElapsed']
    receipts=[Receipt('synthetic',str(i),m+d,s+d,s+d+350,s+d+420) for i,d in enumerate(range(-32000,80001,16000))]
    return p,r,receipts

class MarketProjection(unittest.TestCase):
    def test_dual_control_no_publication_and_raw_immutable(self):
        p,r,refs=fixture();before=digest(p,r);out=assess(p,r,refs,'synthetic');self.assertTrue(out['conditional_both_endpoints_accept'],out)
        self.assertFalse(out['ready']);self.assertFalse(out['publish']);self.assertEqual(before,digest(p,r))
    def test_prefix_only_nonpublishing(self):
        p,r,refs=fixture();p.pop('riskInputs');out=prefix(p,refs,'synthetic');self.assertTrue(out['prefix_ok'],out);self.assertFalse(out['ready']);self.assertFalse(out['publish'])
    def test_future_frame_uncertain(self):
        p,r,refs=fixture();f=p['frames'][-1];raw=json.loads(f['raw']);raw['data'][0]['T']=f['wall']+500;f['raw']=json.dumps(raw)
        out=assess(p,r,refs,'synthetic');self.assertFalse(out['conditional_both_endpoints_accept']);self.assertIn('future',out['reason'])
    def test_raw_pacing_one_ms(self):
        p,r,refs=fixture();r['1w'][1]['requested']-=1;out=assess(p,r,refs,'synthetic');self.assertFalse(out['conditional_both_endpoints_accept']);self.assertIn('pacing',out['reason'])
    def test_stale_ref_or_mode(self):
        p,r,refs=fixture();out=assess(p,r,refs[:3],'synthetic');self.assertFalse(out['conditional_both_endpoints_accept'])
        p['admissionMode']='other';out=assess(p,r,refs,'synthetic');self.assertFalse(out['conditional_both_endpoints_accept'])
if __name__=='__main__':unittest.main()
