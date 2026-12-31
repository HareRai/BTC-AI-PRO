"""Synthetic exact reference slice controls, no real streaming/market."""
import copy,json,unittest
from test_series_replay import synthetic_stream
from receipt_replay import replay
from rolling_reference_chain import RollingReferenceChain

def fixture():
    rows=synthetic_stream(18)
    rows[0].update(os='android',count=365)
    rows[1]['dial_target']='162.159.200.1:4460'
    os=[]
    for i,r in enumerate(rows[3::2]):
        # Test-only synthetic per-sample Android OS delivery stamps.
        r['conditional_valid']=True
        q=replay(r);m=r['boot1_ns']//1000000;w=r['w1_ns']//1000000
        # Source midpoint purely SYNTHETIC comparator, proves no accuracy.
        os.append({'generation':r['generation'],'uid':r['uid_sha256'],'network':'SYNTHETIC_ONLY',
            'osTime':(q['low_epoch_ms']+q['high_epoch_ms'])//2+2,'osElapsed':m+1,'osWall':w+1,
            'osEndElapsed':m+3,'osEndWall':w+3,'observedElapsed':m+4,'observedWall':w+4})
    return rows,os
def cut(rows,os,a,b):return rows[:2]+rows[2+a*2:2+b*2],os[a:b]
class ChainChecks(unittest.TestCase):
    def test_exact_overlap(self):
        rows,os=fixture();c=RollingReferenceChain(7)
        for a,b in ((0,5),(0,5),(3,9),(8,14),(13,18)):
            self.assertIsNotNone(c.accept(7,a,*cut(rows,os,a,b)))
        self.assertEqual(c.last_index,17)
        self.assertEqual(len(c.uid_index),18)
    def test_gap_and_old_stale_overlap(self):
        rows,os=fixture()
        for a,b in ((5,9),(0,4),(2,4)):
            c=RollingReferenceChain(7);self.assertIsNotNone(c.accept(7,0,*cut(rows,os,0,5)))
            self.assertIsNone(c.accept(7,a,*cut(rows,os,a,b)))
            self.assertTrue(c.finished)
    def test_changed_prior_and_reuse(self):
        rows,os=fixture();c=RollingReferenceChain(7);c.accept(7,0,*cut(rows,os,0,5))
        r,o=cut(rows,os,3,9);r=copy.deepcopy(r);r[3]['uid_sha256']='b'*64;o=copy.deepcopy(o);o[0]['uid']='b'*64
        self.assertIsNone(c.accept(7,3,r,o));self.assertTrue(c.finished)
        c=RollingReferenceChain(7);c.accept(7,0,*cut(rows,os,0,5))
        r,o=cut(rows,os,4,10);r=copy.deepcopy(r);o=copy.deepcopy(o);r[5]['uid_sha256']=rows[3]['uid_sha256'];o[1]['uid']=rows[3]['uid_sha256']
        self.assertIsNone(c.accept(7,4,r,o));self.assertTrue(c.finished)
    def test_missing_bracket_or_native_owner(self):
        rows,os=fixture();c=RollingReferenceChain(7);r,o=cut(rows,os,0,5);o=copy.deepcopy(o);del o[0]['osEndElapsed']
        self.assertIsNone(c.accept(7,0,r,o))
        c=RollingReferenceChain(7);self.assertIsNone(c.accept(8,0,*cut(rows,os,0,5)))
        c=RollingReferenceChain(7);self.assertIsNone(c.accept(7,2,*cut(rows,os,2,7)))
if __name__=='__main__':unittest.main()
