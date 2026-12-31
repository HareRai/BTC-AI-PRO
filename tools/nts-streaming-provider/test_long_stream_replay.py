"""Synthetic isolated proof shape/rejection controls. No actual long source."""
import copy,json,unittest
from test_rolling_reference_chain import fixture
from rolling_native_receipt_study import evidence
from projection_study import Point,build_hull
from long_stream_replay import replay

MARKER='NTS_STREAM_CANCELED attempts=5 samples=5 ready=false publish=false'
def make():
    raw,clocks=fixture();raw=raw[:12];clocks=clocks[:5]
    # Synthetic 21s spacing, preserving relative native/header coordinates.
    for i,c in enumerate(clocks):
        a,r=raw[2+2*i:4+2*i];d=i*4;delta=d*1_000_000_000
        for k in ('m0_ns','m1_ns','w0_ns','w1_ns','t1_ns','t2_ns','t3_ns','t4_ns','reference_ns','boot0_ns','boot1_ns'):r[k]+=delta
        for k in ('m0_ns','w0_ns','boot0_ns'):a[k]+=delta
        b=bytearray.fromhex(r['public_header_hex'])
        for off in (16,32,40):b[off:off+4]=(int.from_bytes(b[off:off+4],'big')+d).to_bytes(4,'big')
        r['public_header_hex']=b.hex()
        for k in ('osTime','osElapsed','osWall','osEndElapsed','osEndWall','observedWall','observedElapsed'):c[k]+=d*1000
    g,n,refs=evidence(raw,clocks,require_bracket=True,expected_declared=365,max_samples=12)
    pts=[Point(r.delivered_wall+10,r.delivered+10) for r in refs[2:]]
    h=build_hull(pts,refs,g);first=pts[0]
    initial=build_hull([first],refs[:3],g);lo,hi=initial.low-20,initial.high+20
    proof={'kind':'native-nts-fixed-rolling-research-v1','marketSession':123,'generation':g,'network':n,'capturedWall':pts[-1].wall+10,'capturedElapsed':pts[-1].elapsed+10,'firstIndex':0,'acceptedCount':5,'attemptPending':False,'rows':raw,'os':clocks,'fixed':{'originWall':first.wall,'originElapsed':first.elapsed,'low':lo,'high':hi},'ready':False,'publish':False}
    lines=[]
    for tag,xs in [('NTS_STREAM_RAW',raw),('NTS_STREAM_OS',clocks),('NTS_STREAM_POINT',[{'wall':p.wall,'elapsed':p.elapsed} for p in pts]),('NTS_STREAM_HULL',[{'origin':h.start_elapsed,'low':h.low,'high':h.high,'width':h.high-h.low}]),('NTS_STREAM_ROLLING_PROOF',[proof])]:
        lines.extend(tag+' '+json.dumps(x) for x in xs)
    lines.append(MARKER);return lines
class LongStreamCheck(unittest.TestCase):
    def test_synthetic_cancellation_shape(self):
        r=replay('\n'.join(make()));self.assertTrue(r['fixed_chain_verified']);self.assertFalse(r['ready']);self.assertFalse(r['full_120m'])
    def test_refuse_wrong_proof_or_terminal(self):
        lines=make()
        with self.assertRaises(ValueError):replay('\n'.join(lines[:-1]))
        for i in range(len(lines)):
            if lines[i].startswith('NTS_STREAM_ROLLING_PROOF '):
                p=json.loads(lines[i].split(' ',1)[1]);p['fixed']['low']-=1;lines[i]='NTS_STREAM_ROLLING_PROOF '+json.dumps(p);break
        with self.assertRaises(ValueError):replay('\n'.join(lines))
if __name__=='__main__':unittest.main()
