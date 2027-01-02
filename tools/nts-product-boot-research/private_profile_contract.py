"""Local-only proposed normal-app profile handoff. No default or fixture
fallback, no credentials, no logging/storage/network. Does not configure a
market session or change original risk rules. Keep actual profile on-device.
"""
import json
from app.strategy.config import Profile

def _unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate key')
        d[k]=v
    return d

def _no_constant(_):raise ValueError('nonfinite JSON')

def parse_explicit_profile(raw):
    if type(raw) is not str or not 0<len(raw)<=4096:raise ValueError('explicit profile required')
    data=json.loads(raw,object_pairs_hook=_unique,parse_constant=_no_constant)
    if type(data) is not dict or set(data)!=set(Profile.model_fields):raise ValueError('exact original profile fields required')
    # Original immutable validated model, no custom risk interpretation.
    return Profile.model_validate(data)
