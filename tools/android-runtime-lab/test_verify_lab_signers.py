"""Synthetic format controls, not a certificate or installation evidence."""
import unittest
from verify_lab_signers import compare,USER_V16

def line(prefix,h):return f"{prefix}: certificate SHA-256 digest: {h}\n"
A='a'*64;B='b'*64
class SignerCheck(unittest.TestCase):
    def test_identical_v2_v3(self):
        self.assertTrue(compare(line('V2 Signer',A),line('V3.0 Signer',A))['isolated_app_instrumentation_certificate_match'])
        self.assertTrue(compare(line('Signer #1',A),line('Signer #1',A.upper()))['isolated_app_instrumentation_certificate_match'])
    def test_refuse_real_mismatch_multi_and_unknown(self):
        for app,test in [(line('V2 Signer',A),line('V3.0 Signer',B)),(line('V2 Signer',A)+line('V3.0 Signer',B),line('V3.0 Signer',A)),('',line('V3.0 Signer',A)),(line('not signer',A),line('V2 Signer',A)),(line('V2 Signer',USER_V16),line('V3.0 Signer',USER_V16))]:
            with self.subTest(app=app[:16]),self.assertRaises(ValueError):compare(app,test)
if __name__=='__main__':unittest.main()
