"""Generate explicit synthetic fixtures from the original backend test suite.
Never use real user profiles, account data, or market observations.
"""
import json
import sys
from pathlib import Path

from test_strategy import AT, NAMES, PARAM, QUOTE, RULE, sample
from app.strategy.config import DEFAULT,Profile
from app.strategy.engine import choose
from app.strategy.signals import detect
from app.strategy.validation import publication


def fixture():
    profile=Profile(**PARAM)
    cases=[]
    for index,name in enumerate(NAMES):
        for side in (1,-1):
            analysis=sample(index,side)
            signals=detect(analysis,DEFAULT)
            ticket,_=choose(analysis,signals,QUOTE,RULE,AT,profile,DEFAULT,{})
            assert ticket is not None
            publication(ticket,signals,analysis,profile,DEFAULT,AT,QUOTE,RULE)
            cases.append(dict(label=f"synthetic-{index}-{side}",at=AT,ticket=ticket,
                limits=dict(budget=str(profile.budget),
                            notional=str(min(profile.notional,profile.capital*profile.leverage)),
                            max_active=profile.max_active)))
    assert len(cases)==12
    # Explicit fixture tag; no data from a real device is ever present.
    return dict(kind="SYNTHETIC_TEST_ONLY_NEVER_TRADE",schema=1,cases=cases)

if __name__=="__main__":
    data=json.dumps(fixture(),ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False,default=str)+"\n"
    output=Path(sys.argv[1])
    if len(sys.argv)>2 and sys.argv[2]=="--check":
        assert output.read_text()==data,"synthetic fixture drift"
        print("12 synthetic original independently validated tickets: exact fixture regeneration")
    else:
        output.write_text(data)
        print("12 synthetic original independently validated tickets generated")
