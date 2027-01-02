"""Deterministic cache planning and optional two archived capture check."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

from app.archive import boundary
from app.market import STEPS, Invalid

def load(filename, module):
    spec=importlib.util.spec_from_file_location(module, Path(__file__).with_name(filename))
    instance=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance

proof=load("history-cache-proof.py","history_cache_proof")
base=load("closed-feed-check.py","closed_feed_check").fresh()
at=base["at"]
with tempfile.TemporaryDirectory() as work:
    path=Path(work)/"historical-cache.db"
    a=proof.ArchiveProof(path)
    assert a.plan(at)["planned_history_requests"]==16
    for period,pair in base["periods"].items():
        a.put(period,pair)
    assert a.plan(at)["planned_history_requests"]==0
    a.close()
    a=proof.ArchiveProof(path)
    ready=a.plan(at)
    assert len(ready["cached"])==8 and ready["ready"] is False and ready["publish"] is False
    assert ready["historical_only"] is True
    for when in [at-100000, at+3_600_001,at+60_000,at+300_000,at+900_000]:
        result=a.plan(when)
        expected=[i for i in STEPS if not 0<=when-base["periods"][i][1]["received"]<=proof.MAX_AGE
                  or boundary(i,at)!=boundary(i,when)]
        assert result["refresh"]==expected, (when,result,expected)
    old=copy.deepcopy(base["periods"]["1h"])
    for row in old:
        row["requested"]-=1000;row["received"]-=1000
    a.put("1h",old)
    assert a.plan(at)["cached"]["1h"]["observed"]==base["periods"]["1h"][1]["received"]
    # Even a rehashed corrupt pair is rejected by original independent review.
    original=base["periods"]["15m"]
    for kind in ("checksum","schema","changed_volume","missing_latest","bad_time","partial"):
        pair=copy.deepcopy(original)
        if kind=="changed_volume":pair[1]["rows"][-1]["volume"]+=1
        if kind=="missing_latest":pair[1]["rows"].pop()
        if kind=="partial":pair.pop()
        if kind=="bad_time":pair[0]["requested"]=pair[1]["received"]
        body=proof.encode(pair)
        digest=hashlib.sha256(body.encode()).hexdigest()
        with a.db:
            a.db.execute("UPDATE history_cache SET body=?,digest=?,schema=? WHERE period='15m'",
                         (body,"wrong" if kind=="checksum" else digest,"wrong" if kind=="schema" else proof.SCHEMA))
        assert "15m" in a.plan(at)["refresh"],kind
        with a.db:
            a.db.execute("DELETE FROM history_cache WHERE period='15m'")
        a.put("15m",original)
    a.close()
    print("Historical cache: cold/verified/restart/boundary/age/clock/late writer; 6 corrupt cases denied; no strategy readiness.")
if len(sys.argv)==3:
    old,new=[json.loads(Path(x).read_text()) for x in sys.argv[1:]]
    with tempfile.TemporaryDirectory() as work:
        a=proof.ArchiveProof(Path(work)/"real-public-history.db")
        denied=[]
        for i,pair in old["periods"].items():
            try: a.put(i,pair)
            except Invalid: denied.append(i)
        assert denied==["1m"], denied
        result=a.plan(new["packet"]["wall"])
        assert result["refresh"]==["1m"],result
        print(json.dumps(result,ensure_ascii=False))
        a.close()
