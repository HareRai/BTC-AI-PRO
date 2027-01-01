"""Synthetic host scheduling only; no network nor real waiting."""
import contextlib,io,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
import wait_target_4h as w
class Fake:
    def __init__(self,start,jump=0):self.wall=start;self.mono=100000;self.jump=jump
    def time(self):return self.wall/1000
    def monotonic_ns(self):return self.mono*1000000
    def sleep(self,s):
        d=round(s*1000);self.wall+=d+self.jump;self.mono+=d
class WaitControls(unittest.TestCase):
    def test_exact_predeclared_launch(self):
        with tempfile.TemporaryDirectory() as d,patch.object(w,'time',Fake(w.LAUNCH-400)),contextlib.redirect_stdout(io.StringIO()):
            p=Path(d)/'proof.json';w.wait(p);r=json.loads(p.read_text());self.assertEqual(r['target'],w.T);self.assertEqual(r['actual_host_launch'],w.LAUNCH);self.assertFalse(r['publish'])
    def test_no_late_or_oversize_wait(self):
        for now in (w.LAUNCH+1001,w.LAUNCH-w.MAX_WAIT-1):
            with patch.object(w,'time',Fake(now)),self.assertRaises(ValueError):w.wait('/tmp/not-used')
    def test_clock_jump_refused(self):
        with patch.object(w,'time',Fake(w.LAUNCH-400,2000)),self.assertRaises(ValueError):w.wait('/tmp/not-used')
if __name__=='__main__':unittest.main()
