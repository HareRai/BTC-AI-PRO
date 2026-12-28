"""Offline fixture: independent history entry point, no WebSocket or publication."""
from copy import deepcopy
import json,sys
from pathlib import Path
import closed_feed as feed
from reference_clock_device_fixture import packet_at

fixture=packet_at(1798480320000)
p=fixture["packet"]
payload={"at":p["wall"],"periods":fixture["periods"],"history":{"start":p["startWall"]}}
original=deepcopy(payload)
calls=[]
def prohibited(*args,**kwargs):
    calls.append(1)
    raise AssertionError("independent history must not detect strategy")
feed.detect=prohibited
out=feed.analyze(payload)
assert out["history"]=={"confirmed":True,"live_ready":False,"publish":False}
assert "recovery" not in out and out["publish"] is False and out["strategy"]=="未开放"
assert set(out["periods"])==set(feed.STEPS) and all(r["ready"] for r in out["periods"].values())
assert all(s["state"]=="未评估" for a in out["assessment"] for s in a["sides"])
assert not calls and payload==original
checks=7
for label,mutate in (
    ("missing period",lambda x:x["periods"].pop("5m")),
    ("missing second page",lambda x:x["periods"]["1m"].pop()),
    ("different volume",lambda x:x["periods"]["1m"][1]["rows"][-1].update(volume="999")),
    ("early page",lambda x:x["history"].update(start=x["periods"]["1w"][0]["requested"]+1)),
    ("extra proof field",lambda x:x["history"].update(ready=True)),
    ("duplicate mode",lambda x:x.update(recovery={})),
    ("same request",lambda x:x["periods"]["1m"][1].update(requested=x["periods"]["1m"][0]["requested"])),
    ("one late bar",lambda x:x["periods"]["5m"][0]["rows"][-1].update(time=x["periods"]["5m"][0]["end"])),
    ("deadline",lambda x:x.update(at=x["history"]["start"]+95001)),
    ("extra period",lambda x:x["periods"].update(OTHER=[])),
    ("backward request order",lambda x:x["periods"]["1d"].reverse()),
    ("noninteger start",lambda x:x["history"].update(start=True)),
):
    bad=deepcopy(payload);mutate(bad)
    try: feed.analyze(bad)
    except (ValueError,KeyError,TypeError,ArithmeticError): checks+=1
    else: raise AssertionError(label)
assert not calls
print("INDEPENDENT_HISTORY_PASS",checks)
if len(sys.argv)==2:
    Path(sys.argv[1]).write_text(json.dumps(payload,separators=(",",":")),encoding="utf-8")
