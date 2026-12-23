"""Synthetic original full-candidate validation; never publishes."""
import json
from pathlib import Path
from app.strategy.config import Profile, DEFAULT
from app.strategy.engine import choose
from app.strategy.signals import detect
from app.strategy.validation import publication
from two_phase_eval import decision_on_fresh_observation

def check(path):
    result=[]
    for c in json.loads(Path(path).read_text()):
        a,at,quote,rule=c["frame"],c["at"],c["quote"],c["contract"]
        profile=Profile(**c["params"])
        signals=detect(a,DEFAULT)
        expected,_=choose(a,signals,quote,rule,at,profile,DEFAULT,{})
        got=decision_on_fresh_observation(a,signals,{"quote":quote},
            {"contract":rule,"funding":{},"profile":profile.model_dump(mode="json")},at)
        assert got["publish"] is False
        if expected is not None:
            publication(expected,signals,a,profile,DEFAULT,at,quote,rule)
            assert got.get("ticket")==expected,(c["label"],got.get("state"))
        else:
            assert "ticket" not in got
        changed=decision_on_fresh_observation(a,signals,{"quote":quote|{"time":at-10001}},
            {"contract":rule,"funding":{},"profile":profile.model_dump(mode="json")},at)
        assert not changed["publish"] and "ticket" not in changed
        result.append({"label":c["label"],"validated_private":expected is not None,"aged_quote_blocked":True})
    assert any(x["validated_private"] for x in result)
    print(json.dumps(result,ensure_ascii=False))
    return result
