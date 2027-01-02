import json, unittest
from pathlib import Path
from receipt_replay import replay,replay_stream

BASE=Path(__file__).with_name('evidence')/'host-53021191128.json'
class ReceiptReplay(unittest.TestCase):
    def test_actual_host_receipt_is_conditional(self):
        s=replay(json.loads(BASE.read_text())); self.assertEqual(s['width_ms'],72)
        self.assertFalse(s['ready']);self.assertFalse(s['publish']);self.assertFalse(s['utc_authority_established'])
        self.assertFalse(s['independent_cryptographic_reauthentication'])
    def test_real_android_receipt_is_conditional(self):
        row=json.loads((BASE.parent/'android-53023624379.json').read_text())
        s=replay(row);self.assertEqual(s['width_ms'],72);self.assertFalse(s['ready'])
        self.assertEqual(s['reported_rtt_ns'],3219184)
    def test_stream_requires_declared_transport(self):
        # Synthetic framing around fixed public host receipt, not live Android.
        start={'kind':'start','os':'linux','host':'time.cloudflare.com','ready':False,'publish':False}
        tls={'kind':'tls','server':'time.cloudflare.com:4460','verified':True,'alpn':'ntske/1','dial_target':'time.cloudflare.com:4460','cert_sha256':'a'*64}
        row=json.loads(BASE.read_text());encode=lambda: '\n'.join(map(json.dumps,[start,tls,row]))
        self.assertEqual(replay_stream(encode(),'linux')['width_ms'],72)
        with self.assertRaises(ValueError):replay_stream(encode(),'android')
        tls['dial_target']='162.159.200.1:4460'
        with self.assertRaises(ValueError):replay_stream(encode(),'linux')
    def test_mutations_rejected(self):
        for key,value in [('authenticated',False),('ready',True),('source','example.invalid'),('t2_ns',0),('root_delay_ns',0),('round_trip_ns',0),('m1_ns',500000000),('w1_ns',0),('leap',3),('uid_sha256','oops'),('public_header_hex','00'*48)]:
            s=json.loads(BASE.read_text());s[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):replay(s)

if __name__=='__main__': unittest.main()
