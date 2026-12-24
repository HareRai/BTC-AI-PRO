"""Once-only host probe of native-shaped public recording, not an Android test.
No user/account/profile inputs and no strategy publication. Raw evidence stays
in the caller's private output directory. Never retries a failed request.
"""
import hashlib
import json
import sys
import threading
import time
import gzip
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,build_opener

from websockets.sync.client import connect
import live_core as core
from live_replay import check_live_recording
from live_public_probe import NoRedirect, URL, page
from app.market import STEPS

PUBLIC="https://open-api.bingx.com/openApi/swap/v2/quote/"


def meta(name):
    params={"symbol":"BTC-USDT"}
    if name=="fundingRate":params["limit"]=10
    requested=core.now()
    with build_opener(NoRedirect()).open(Request(PUBLIC+name+"?"+urlencode(params),
                                                 headers={"Accept":"application/json"}),timeout=5) as res:
        raw=res.read(524289)
    received=core.now()
    if len(raw)>524288 or received-requested>10000:raise ValueError("metadata bound")
    body=json.loads(raw)
    if type(body.get("code")) is not int or body["code"]!=0:
        raise ValueError(name+" business code "+str(body.get("code"))[:20])
    return dict(requested=requested,received=received,raw=body)


def main(out):
    out.mkdir(parents=True,exist_ok=True)
    lock=threading.RLock()
    stop=threading.Event()
    ready=threading.Event()
    packet=None
    failure=[]
    inputs={}
    periods={}
    start=time.monotonic()
    deadline=start+95
    monotonic=lambda:time.monotonic_ns()//1000000
    counts={"rest":0,"periods":0,"risk":0}
    ack=set()
    ping=False
    def listen():
        nonlocal packet,ping
        try:
            with connect(URL,open_timeout=10,close_timeout=2,max_size=1048576) as ws:
                with lock:packet=dict(session=1,startWall=core.now(),startElapsed=monotonic(),frames=[])
                for topic in core.TOPICS:
                    ws.send(json.dumps(dict(id=topic,dataType=topic,reqType="sub")))
                total=0
                while not stop.is_set() and time.monotonic()<deadline:
                    try:raw=ws.recv(timeout=1)
                    except TimeoutError:continue
                    if isinstance(raw,bytes):
                        if raw.startswith(b"\x1f\x8b"):
                            import io
                            raw=gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577)
                        if len(raw)>1048576:raise ValueError("raw bound")
                        raw=raw.decode("utf-8",errors="strict")
                    total+=len(raw.encode("utf-8"))
                    with lock:
                        if total>8*1024*1024 or len(packet["frames"])>=4096:raise ValueError("buffer bound")
                        packet["frames"].append(dict(wall=core.now(),elapsed=monotonic(),raw=raw))
                        if raw=="Ping":
                            ws.send("Pong");ping=True
                        else:
                            obj=json.loads(raw)
                            if type(obj.get("code")) is int and obj["code"]==0 and obj.get("id") in core.TOPICS and not obj.get("data"):
                                ack.add(obj["id"])
                        if len(ack)==9 and ping:ready.set()
        except Exception as exc:
            failure.append(type(exc).__name__+": "+str(exc)[:120])
        finally:stop.set()

    t=threading.Thread(target=listen,daemon=True)
    t.start()
    report={"mode":"real public host-only native-shaped recording","publish":False,"ready":False}
    previous=0.
    def paced(call):
        nonlocal previous
        delay=max(0.,2.5-(time.monotonic()-previous))
        if delay:time.sleep(delay)
        if stop.is_set() or time.monotonic()+6>=deadline:raise RuntimeError("session or deadline")
        previous=time.monotonic()
        result=call()
        counts["rest"]+=1
        return result
    try:
        if not ready.wait(25) or stop.is_set():raise RuntimeError("subscription/heartbeat timeout")
        for period in reversed(tuple(STEPS)):
            if period=="1m":
                for name in ("contracts","premiumIndex","fundingRate"):
                    inputs[name]=paced(lambda name=name:meta(name));counts["risk"]+=1
            end=core.boundary(period,core.now())
            pair=[paced(lambda period=period,end=end:page(period,500,end)) for _ in range(2)]
            periods[period]=pair
            counts["periods"]+=1
        with lock:
            if stop.is_set():raise RuntimeError("disconnected during capture")
            packet.update(wall=core.now(),elapsed=monotonic(),riskInputs=inputs)
            # Freeze while socket is open, then close immediately; result is historical.
            stop.set()
            evidence=json.dumps(dict(packet=packet,periods=periods),ensure_ascii=False,separators=(",",":")).encode()
        (out/"raw-public-recording.json").write_bytes(evidence)
        report["sha256"]=hashlib.sha256(evidence).hexdigest()
        report["bytes"]=len(evidence)
        frozen=json.loads(evidence)
        report["result"]=check_live_recording(frozen["packet"],frozen["periods"])
        report["ready"]=report["result"]["ready"]
    except Exception as exc:
        report["failure"]=type(exc).__name__+": "+str(exc)[:120]
    finally:
        stop.set();t.join(timeout=15)
    report.update(counts=counts,acknowledged=len(ack),heartbeat=ping,
                  frames=len(packet["frames"]) if packet else 0,transport_errors=failure)
    report["duration_seconds"]=round(time.monotonic()-start,3)
    print(json.dumps(report,ensure_ascii=False))
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False))
    return int(not report["ready"])


if __name__=="__main__":
    raise SystemExit(main(Path(sys.argv[1])))
