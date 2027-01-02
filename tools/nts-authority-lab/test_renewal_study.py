import unittest
from dataclasses import replace
from renewal_study import Snapshot,study
W=1798743516000

def rows():
    return [Snapshot('g',str(i),i*16000,i*16000+100,W+i*16000+65,W+i*16000+135) for i in range(5)]
class RenewalStudy(unittest.TestCase):
    def test_five_16s_samples(self):
        r=study(rows(),'g');self.assertEqual([x['fresh_samples'] for x in r['series']],[1,2,3,3,3]);self.assertFalse(r['ready'])
    def test_fast_poll_refused(self):
        s=rows();s[1]=replace(s[1],start=15999,anchor=16099)
        with self.assertRaises(ValueError):study(s,'g')
    def test_expired_not_narrowing(self):
        s=rows();a=study(s,'g');s[0]=replace(s[0],low=s[0].low+10);b=study(s,'g');self.assertEqual(a['series'][-1],b['series'][-1])
    def test_conflicting_fresh_refused(self):
        s=rows();s[2]=replace(s[2],low=s[2].low+100,high=s[2].high+100)
        with self.assertRaises(ValueError):study(s,'g')
    def test_session_or_uid_replay(self):
        for kwargs in ({'generation':'other'},{'uid':'0'}):
            s=rows();s[1]=replace(s[1],**kwargs)
            with self.assertRaises(ValueError):study(s,'g')
    def test_gap_refused(self):
        s=rows();s[1]=replace(s[1],start=47000,anchor=47100,low=W+47065,high=W+47135)
        with self.assertRaises(ValueError):study(s,'g')
    def test_wide_or_slow_refused(self):
        for kwargs in ({'high':W+401},{'anchor':301}):
            s=rows();s[0]=replace(s[0],**kwargs)
            with self.assertRaises(ValueError):study(s,'g')
    def test_fresh_count_preserved(self):
        s=[Snapshot('g',str(i),i*24000,i*24000+100,W+i*24000+65,W+i*24000+135) for i in range(5)]
        with self.assertRaises(ValueError):study(s,'g')
if __name__=='__main__': unittest.main()
