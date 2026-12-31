"""Synthetic controls using archived PUBLIC packet headers.
No test fixture is a live streaming or clock authority receipt."""
import copy,json,unittest
from pathlib import Path
from native_capture_replay import evidence
from receipt_replay import replay
from projection_study import Point,build_hull

class NativeProofControls(unittest.TestCase):
    def setUp(self):
        # The archive contains real time packet headers from a separate batch
        # test; Java per-sample coordinates below are fabricated TEST ONLY.
        candidates=[Path(__file__).parent.parent/'nts-authority-lab/evidence/app-series-53026599559.txt',
                    Path('pr-research/tools/nts-authority-lab/evidence/app-series-53026599559.txt')]
        p=next(x for x in candidates if x.is_file())
        self.raw=[json.loads(l.split('NTS_APP_RAW ',1)[1]) for l in p.read_text().splitlines() if l.startswith('NTS_APP_RAW ')]
        self.raw[0]['count']=9
        self.clocks=[]
        for r in self.raw[3::2]:
            r['conditional_valid']=True
            q=replay(r);m=r['boot1_ns']//1000000;w=r['w1_ns']//1000000
            # Synthetic OS comparator: independent network time NOT claimed.
            self.clocks.append({'generation':r['generation'],'uid':r['uid_sha256'],'network':'SYNTHETIC_TEST_ONLY','osTime':w+450+1,'osElapsed':m+1,'osWall':w+1,'observedElapsed':m+3,'observedWall':w+3})
    def test_count(self):
        for n in (3,4,5):
            g,net,refs=evidence(self.raw[:2+2*n],self.clocks[:n])
            self.assertEqual(len(refs),n)
            self.assertEqual(net,'SYNTHETIC_TEST_ONLY')
    def test_full_os_bracket(self):
        # Synthetic only: actual archived old batch has no end bracket.
        clocks=copy.deepcopy(self.clocks)
        for q in clocks:
            q['osEndElapsed']=q['osElapsed']+12;q['osEndWall']=q['osWall']+12
            q['observedElapsed']=q['osEndElapsed']+1;q['observedWall']=q['osEndWall']+1
        self.assertEqual(len(evidence(self.raw,clocks,require_bracket=True)[2]),5)
        with self.assertRaises(ValueError):evidence(self.raw,self.clocks,require_bracket=True)
        late=copy.deepcopy(clocks);late[0]['osEndElapsed']=late[0]['osElapsed']+21
        late[0]['osEndWall']=late[0]['osWall']+21;late[0]['observedElapsed']=late[0]['osEndElapsed']+1;late[0]['observedWall']=late[0]['osEndWall']+1
        with self.assertRaises(ValueError):evidence(self.raw,late,require_bracket=True)
        bad=copy.deepcopy(clocks);bad[0]['osEndWall']+=6;bad[0]['observedWall']+=6
        with self.assertRaises(ValueError):evidence(self.raw,bad,require_bracket=True)
    def test_not_retroactive(self):
        g,_,refs=evidence(self.raw[:8],self.clocks[:3]);p=refs[2]
        for t in (p.elapsed,p.delivered):
            with self.assertRaises(ValueError):build_hull([Point(p.wall+t-p.elapsed,t)],refs,g)
        self.assertIsNotNone(build_hull([Point(p.delivered_wall+1,p.delivered+1)],refs,g))
    def test_refuse_mutations(self):
        changes=[(0,'count',5),(0,'ready',True),(1,'verified',False),(2,'index',1),(3,'conditional_valid',False),(3,'uid_sha256','0'*64),(3,'boot1_ns',1),(5,'ntp_destination','evil.invalid:123')]
        for i,k,v in changes:
            rows=copy.deepcopy(self.raw);rows[i][k]=v
            with self.subTest(k=k),self.assertRaises((ValueError,KeyError,TypeError)):evidence(rows,self.clocks)
        for i,k,v in [(1,'network','other'),(1,'osTime',1790000000000),(1,'observedElapsed',0),(1,'uid','0'*64),(1,'observedWall',1790000000000)]:
            clocks=copy.deepcopy(self.clocks);clocks[i][k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):evidence(self.raw,clocks)
        with self.assertRaises(ValueError):evidence(self.raw[:-1],self.clocks)
        with self.assertRaises(ValueError):evidence(self.raw[:6],self.clocks[:2])

if __name__=='__main__':unittest.main()
