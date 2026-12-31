"""Synthetic Java framing around real Android shell series; not an app test."""
from pathlib import Path
import json,unittest
from app_replay import app_replay
from receipt_replay import replay
BASE=Path(__file__).with_name('evidence')/'android-series-53024222112.jsonl'

def fixture():
    lines=BASE.read_text().splitlines();rows=[json.loads(l) for l in lines];samples=[r for r in rows if r.get('kind')=='authenticated_sample']
    # Synthetic Java observations only, never purport to be actual app rows.
    clocks=[]
    for phase,r,shift in [('before',samples[0],-500),('after',samples[-1],500)]:
        a=r['boot1_ns']+shift*1_000_000;b=a+2_000_000;wall=r['w1_ns']//1_000_000+shift
        q=replay(r);n=(q['low_epoch_ms']+q['high_epoch_ms'])//2+shift
        clocks.append({'phase':phase,'boot0_ns':a,'boot1_ns':b,'w0_ms':wall,'w1_ms':wall+2,'os_network_ms':n,'network_id':'synthetic-network'})
    return lines,clocks

def encode(lines,clocks):return '\n'.join(['NTS_APP_CLOCK '+json.dumps(c) for c in clocks]+['NTS_APP_RAW '+l for l in lines]+['NTS_APP_ACQUISITION_COMPLETE attempts=5 ready=false publish=false'])
class AppReplay(unittest.TestCase):
    def test_actual_disposable_app_receipt(self):
        r=app_replay((BASE.parent/'app-series-53026599559.txt').read_text())
        self.assertTrue(r['java_go_boot_lineage_consistent']);self.assertEqual(r['series'][-1]['width_ms'],90);self.assertFalse(r['ready'])
    def test_synthetic_brackets(self):
        lines,c=fixture();r=app_replay(encode(lines,c));self.assertTrue(r['java_go_boot_lineage_consistent']);self.assertFalse(r['ready'])
    def test_conflict_or_missing(self):
        for key,value in [('network_id','wrong'),('os_network_ms',0),('boot0_ns',0),('w0_ms',0)]:
            l,c=fixture();c[-1][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):app_replay(encode(l,c))
    def test_incomplete(self):
        l,c=fixture();del l[-1]
        with self.assertRaises(ValueError):app_replay(encode(l,c))
if __name__=='__main__':unittest.main()
