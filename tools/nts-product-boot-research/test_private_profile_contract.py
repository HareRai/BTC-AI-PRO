import json,unittest
from private_profile_contract import parse_explicit_profile
from rolling_worker_protocol import SETTINGS # local SYNTHETIC fixture only
from app.strategy.config import Profile
class ProfileContract(unittest.TestCase):
    def test_original_exact_model(self):
        raw=json.dumps(SETTINGS,ensure_ascii=False)
        self.assertEqual(parse_explicit_profile(raw),Profile.model_validate(SETTINGS))
        other=dict(SETTINGS,capital='73.50',risk='0.5') # synthetic different inputs
        self.assertEqual(parse_explicit_profile(json.dumps(other)),Profile.model_validate(other))
        self.assertNotEqual(parse_explicit_profile(raw),parse_explicit_profile(json.dumps(other)))
    def test_no_fallback_or_partial(self):
        for value in ('','{}','null','[]',None,json.dumps({k:v for k,v in SETTINGS.items() if k!='capital'})):
            with self.assertRaises((ValueError,TypeError)):parse_explicit_profile(value)
    def test_duplicate_or_unknown(self):
        for raw in ('{"capital":"1",'+json.dumps(SETTINGS)[1:],json.dumps(dict(SETTINGS,account='synthetic'))):
            with self.assertRaises(ValueError):parse_explicit_profile(raw)
    def test_original_risk_constraints_unchanged(self):
        for data in (dict(SETTINGS,risk='101'),dict(SETTINGS,leverage='0'),dict(SETTINGS,shares=[90,90,90]),dict(SETTINGS,enabled=[]),dict(SETTINGS,capital=float('nan'))):
            with self.assertRaises(ValueError):parse_explicit_profile(json.dumps(data))
if __name__=='__main__':unittest.main()
