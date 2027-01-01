"""Synthetic exact reference slice controls, no real streaming/market."""
import copy,json,unittest
from test_series_replay import synthetic_stream
from receipt_replay import replay
from rolling_reference_chain import RollingReferenceChain

def fixture(count=18):
    rows=synthetic_stream(count)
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
    def test_earlier_exact_receipt_needed_by_late_rest_pair(self):
        rows,os=fixture();c=RollingReferenceChain(7)
        for a,b in ((0,5),(3,9),(5,11),(6,11),(5,11),(5,12),(8,18),(6,18)):
            self.assertIsNotNone(c.accept(7,a,*cut(rows,os,a,b)))
        self.assertEqual(c.last_index,17)
        self.assertEqual(len(c.accepted_pairs),18)
        self.assertEqual(len(c.uid_index),18)
    def test_earlier_changed_receipt_still_terminal(self):
        rows,os=fixture()
        for mutation in ('old_clock','old_uid','earlier_gap','reversal','other_owner'):
            c=RollingReferenceChain(7)
            for a,b in ((0,5),(3,9),(6,11)):self.assertIsNotNone(c.accept(7,a,*cut(rows,os,a,b)))
            a,b,owner=5,11,7
            if mutation=='earlier_gap':a,b=11,15
            if mutation=='reversal':a,b=5,10
            if mutation=='other_owner':owner=8
            r,o=cut(rows,os,a,b);r=copy.deepcopy(r);o=copy.deepcopy(o)
            if mutation=='old_clock':o[0]['osTime']+=1
            if mutation=='old_uid':r[3]['uid_sha256']='b'*64;o[0]['uid']='b'*64
            self.assertIsNone(c.accept(owner,a,r,o),mutation)
            self.assertTrue(c.finished,mutation)
            self.assertFalse(c.accepted_pairs,mutation)
            self.assertIsNone(c.accept(7,6,*cut(rows,os,6,11)),mutation)
    def test_bounded_full_long_generation(self):
        rows,os=fixture(366);c=RollingReferenceChain(7)
        self.assertIsNotNone(c.accept(7,0,*cut(rows,os,0,5)))
        for end in range(6,366):
            start=max(0,end-6)
            self.assertIsNotNone(c.accept(7,start,*cut(rows,os,start,end)))
        self.assertEqual(len(c.accepted_pairs),365)
        self.assertEqual(len(c.uid_index),365)
        self.assertIsNotNone(c.accept(7,353,*cut(rows,os,353,365)))
        self.assertIsNone(c.accept(7,360,*cut(rows,os,360,366)))
        self.assertTrue(c.finished)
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
