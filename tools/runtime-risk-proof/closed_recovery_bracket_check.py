"""Synthetic independent closed-history proof, no live network or publication."""
from copy import deepcopy
import json
import sys
from pathlib import Path
import closed_feed as feed
from reference_clock_device_fixture import packet_at

p,r,e=(None,None,None)
fixture=packet_at(1798480320000)
p=fixture["packet"];r=fixture["periods"]
start=p["startWall"]
prior=start-301000
opening=prior//60000*60000
payload={"at":p["wall"],"periods":r,"recovery":{"open":opening,"priorReceipt":prior,"start":start}}
original=deepcopy(payload)
calls=[]
def prohibited(*args,**kwargs):
    calls.append(1)
    raise AssertionError("historical recovery must not detect strategy")
feed.detect=prohibited
out=feed.analyze(payload)
assert out["recovery"]=={"affected_open":opening,"confirmed":True,"live_ready":False,"publish":False}
assert set(out["periods"])=={"1m","5m","15m","30m","1h","4h","1d","1w"}
assert all(x["ready"] for x in out["periods"].values())
assert out["strategy"]=="未开放" and out["publish"] is False
assert all(s["state"]=="未评估" for a in out["assessment"] for s in a["sides"])
assert not calls and payload==original
checks=7
for label,mutate in (
    ("missing period",lambda x:x["periods"].pop("5m")),
    ("missing second read",lambda x:x["periods"]["1m"].pop()),
    ("different volume",lambda x:x["periods"]["1m"][1]["rows"][-1].update(volume="999")),
    ("early start",lambda x:x["recovery"].update(start=prior+299999)),
    ("nonaligned original open",lambda x:x["recovery"].update(open=opening+1)),
    ("old row outside archive",lambda x:x["recovery"].update(open=opening-1000*60000,priorReceipt=prior-1000*60000)),
    ("same request",lambda x:x["periods"]["1m"][1].update(requested=x["periods"]["1m"][0]["requested"])),
    ("one late bar",lambda x:x["periods"]["5m"][0]["rows"][-1].update(time=x["periods"]["5m"][0]["end"])),
    ("deadline",lambda x:x.update(at=start+95001)),
    ("wrong receipt",lambda x:x["recovery"].update(priorReceipt=opening+60000)),
):
    bad=deepcopy(payload);mutate(bad)
    try: feed.analyze(bad)
    except (ValueError,KeyError,TypeError,ArithmeticError): checks+=1
    else: raise AssertionError(label)
assert not calls
print("BRACKET_CLOSED_RECOVERY_PASS",checks)
if len(sys.argv)==2:
    Path(sys.argv[1]).write_text(json.dumps(payload,separators=(",",":")),encoding="utf-8")
