"""DISPOSABLE OFFLINE TEST WORKER ONLY: exercise private transport using
pinned ORIGINAL synthetic journal case. No real market, native time proof,
strategy decision, user profile, or publication. Never stage in normal app.
Only the isolated build supplies the pinned fixture module. No fixture mode
in the product worker itself or its normal private transport.
"""
import json,hashlib
from copy import deepcopy
from types import SimpleNamespace
from interval_study import require
from product_private_pair_worker import dispatch_pair_product,exact_private_pair,identity
from synthetic_pair_fixture import ORIGINAL_CASES_JSON

class SyntheticDual:
    active=True;current=True
    def close(self,reason):self.active=False;self.current=False

def fixture_pair():
    raw=ORIGINAL_CASES_JSON.encode();require(hashlib.sha256(raw).hexdigest()=='782910de17d7d553e2e1deb6f099100cd7d7895fedcfa87583f551d16584c1de','pinned synthetic fixture')
    root=json.loads(raw);require(root['kind']=='SYNTHETIC_TEST_ONLY_NEVER_TRADE' and len(root['cases'])==12,'fixture scope')
    c=root['cases'][0];a={'ticket':deepcopy(c['ticket']),'limits':deepcopy(c['limits']),'at':c['at']}
    a['quote']={'symbol':a['ticket']['symbol'],'price':a['ticket']['price'],'time':a['ticket']['market_time']}
    b=deepcopy(a);b['at']+=5;b['ticket']['created']+=5;b['ticket']['next_check']+=5;b['ticket']['contract']['checked']+=5
    receipts=[{'ready':False,'publish':False,'independent_candidate':True,'rehearsal':v} for v in (a,b)]
    return exact_private_pair(receipts,{(a['ticket']['contract']['checked'],b['ticket']['contract']['checked'])},(a['at'],b['at']))

def dispatch_fixture(study,mode,raw,metadata):
    r=dispatch_pair_product(study,mode,raw,metadata)
    if mode=='configure_explicit' and r.get('profile_accepted') is True:
        # Explicitly synthetic current and callback for the transport test,
        # not a forged original strategy/market receipt or native source.
        require(metadata['revision']==7 and metadata['owner_generation']==3,'synthetic fixture identity')
        study.env=SimpleNamespace(session=1);study.dual=SyntheticDual()
        key=identity(21,1,7,3)
        study._pair_inbox.stage(key,fixture_pair())
        study._pair_inbox.confirm(key,{'callback_verified':True,'ready':False,'publish':False})
    return r
