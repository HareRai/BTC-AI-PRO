"""Synthetic mutations around publicly recorded single Linux receipt.
Never interpreted as a real five-sample NTS run or Android evidence.
"""
import copy, hashlib, json, unittest
from pathlib import Path
from series_replay import replay_series

BASE=Path(__file__).with_name('evidence')/'host-53021191128.json'
G='a'*32

def synthetic_stream(count=5):
    head={'kind':'start','os':'linux','host':'time.cloudflare.com','count':count,'generation':G,'ready':False,'publish':False}
    tls={'kind':'tls','server':'time.cloudflare.com:4460','verified':True,'alpn':'ntske/1','dial_target':'time.cloudflare.com:4460','cert_sha256':'b'*64}
    rows=[head,tls]
    for i in range(count):
        # Integer 17s shifts preserve packet fractional fields and all four
        # NTP times. UID/session are synthetic labels, not crypto proof.
        r=json.loads(BASE.read_text());d=i*17;delta=d*1_000_000_000
        for k in ('m0_ns','m1_ns','w0_ns','w1_ns','t1_ns','t2_ns','t3_ns','t4_ns','reference_ns'):r[k]+=delta
        raw=bytearray.fromhex(r['public_header_hex'])
        for off in (16,32,40):raw[off:off+4]=(int.from_bytes(raw[off:off+4],'big')+d).to_bytes(4,'big')
        r['public_header_hex']=raw.hex();r.update(index=i,generation=G,boot0_ns=r['m0_ns']+9_000_000_000,boot1_ns=r['m1_ns']+9_000_000_000,poll_ns=1_000_000_000,uid_sha256=hashlib.sha256(str(i).encode()).hexdigest())
        rows.append({k:r[k] for k in ('index','generation','m0_ns','w0_ns','boot0_ns')}|{'kind':'attempt'});rows.append(r)
    return rows

def encode(rows):return '\n'.join(map(json.dumps,rows))
class SeriesReplay(unittest.TestCase):
    def test_real_sanitized_dual_series(self):
        for platform,width in [('linux',77),('android',78)]:
            raw=(BASE.parent/f'{platform}-series-53024222112.jsonl').read_text()
            r=replay_series(raw,platform);self.assertEqual(r['series'][-1]['width_ms'],width);self.assertFalse(r['ready'])
    def test_nine_capture_series_synthetic(self):
        r=replay_series(encode(synthetic_stream(9)),'linux',expected_count=9);self.assertEqual(len(r['series']),9);self.assertFalse(r['ready'])
        with self.assertRaises(ValueError):replay_series(encode(synthetic_stream(9)),'linux')
    def test_all_five_synthetic(self):
        r=replay_series(encode(synthetic_stream()),'linux');self.assertEqual(r['series'][-1]['fresh_samples'],3);self.assertFalse(r['ready']);self.assertFalse(r['publish'])
    def test_missing_attempt(self):
        rows=synthetic_stream();del rows[-2]
        with self.assertRaises(ValueError):replay_series(encode(rows),'linux')
    def test_bad_attempt_lineage(self):
        rows=synthetic_stream();rows[-2]['generation']='wrong'
        with self.assertRaises(ValueError):replay_series(encode(rows),'linux')
    def test_duplicate_uid(self):
        rows=synthetic_stream();rows[-1]['uid_sha256']=rows[-3]['uid_sha256']
        with self.assertRaises(ValueError):replay_series(encode(rows),'linux')
    def test_suspend(self):
        rows=synthetic_stream();rows[-1]['boot1_ns']+=20_000_000
        with self.assertRaises(ValueError):replay_series(encode(rows),'linux')
    def test_wrong_source_poll(self):
        rows=synthetic_stream();rows[3]['poll_ns']=64_000_000_000
        with self.assertRaises(ValueError):replay_series(encode(rows),'linux')
    def test_wrong_platform(self):
        with self.assertRaises(ValueError):replay_series(encode(synthetic_stream()),'android')
if __name__=='__main__':unittest.main()
