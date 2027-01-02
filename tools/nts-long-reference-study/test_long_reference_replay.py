"""Synthetic safety mutations only, never actual 120m evidence."""
import copy,json,unittest
from test_series_replay import synthetic_stream,encode
from long_reference_replay import long_reference_replay,COUNT

def fixture():
    rows=synthetic_stream(COUNT)
    # Existing synthetic rows have 17s spacing; make independent 21s test
    # spacing preserving all recorded header fractions. NO live claims.
    for i in range(COUNT):
        a,r=rows[2+2*i:4+2*i];d=i*4;delta=d*1_000_000_000
        for k in ('m0_ns','m1_ns','w0_ns','w1_ns','t1_ns','t2_ns','t3_ns','t4_ns','reference_ns','boot0_ns','boot1_ns'):r[k]+=delta
        for k in ('m0_ns','w0_ns','boot0_ns'):a[k]+=delta
        b=bytearray.fromhex(r['public_header_hex'])
        for off in (16,32,40):b[off:off+4]=(int.from_bytes(b[off:off+4],'big')+d).to_bytes(4,'big')
        r['public_header_hex']=b.hex();r['conditional_valid']=True
    return rows
class LongReferenceChecks(unittest.TestCase):
    def test_predeclared_fixture(self):
        r=long_reference_replay(encode(fixture()))
        self.assertEqual(r['authenticated_samples'],365)
        self.assertGreaterEqual(r['actual_certified_duration_ms'],7200000)
        self.assertFalse(r['ready']);self.assertFalse(r['publish'])
    def test_reject_missing_and_mutation(self):
        rows=fixture()
        with self.assertRaises(ValueError):long_reference_replay(encode(rows[:-2]))
        for i,k,v in [(0,'count',9),(3,'conditional_valid',False),(3,'boot1_ns',0),(5,'ntp_destination','example.invalid:123'),(7,'uid_sha256',rows[5]['uid_sha256'])]:
            mutated=copy.deepcopy(rows);mutated[i][k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):long_reference_replay(encode(mutated))
    def test_reject_faster_poll(self):
        rows=synthetic_stream(COUNT)
        for r in rows[3::2]:r['conditional_valid']=True
        with self.assertRaises(ValueError):long_reference_replay(encode(rows))
if __name__=='__main__':unittest.main()
