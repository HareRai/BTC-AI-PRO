"""Offline synthetic orchestration checks, no subprocess or market network."""
import io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from test_series_replay import synthetic_stream
from host_market_capture import Source

class FakeProc:
    def __init__(self,rows):self.stdout=io.StringIO('\n'.join(map(json.dumps,rows))+'\n')
    def wait(self,timeout=None):return 0

class HostCaptureChecks(unittest.TestCase):
    def test_synthetic_fixed_series_lineage(self):
        with tempfile.TemporaryDirectory() as t,patch('host_market_capture.clock_mapping',return_value={'offset_ms':9000}):
            s=Source(Path('/not-executed'),Path(t));s.process=FakeProc(synthetic_stream(9));s.consume()
            self.assertIsNone(s.error);self.assertEqual(len(s.refs),9);self.assertTrue(s.done.is_set())
            self.assertFalse(json.loads((Path(t)/'nts-conditional.json').read_text())['ready'])
    def test_refusal_preserved(self):
        with tempfile.TemporaryDirectory() as t,patch('host_market_capture.clock_mapping',return_value={'offset_ms':9000}):
            rows=synthetic_stream(9);rows[3]['generation']='wrong';s=Source(Path('/not-executed'),Path(t));s.process=FakeProc(rows);s.consume()
            self.assertIsNotNone(s.error);self.assertEqual(len(s.refs),0);self.assertTrue(s.done.is_set())
if __name__=='__main__':unittest.main()
