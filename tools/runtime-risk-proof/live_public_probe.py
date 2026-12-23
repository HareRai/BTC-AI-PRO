"""Bounded host-only real public probe for the experimental admission adapter.

No strategy evaluation or publication. No account or credentials. One socket,
sequential paired closed-bar reads, no retry on failure or rate limiting.
Run with the existing backend dependencies and prepared proof sources.
"""
import json
import threading
import time
from collections import Counter
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from websockets.sync.client import connect
import live_core as core
from live_observation import Observation
from app.market import STEPS

URL = "wss://open-api-swap.bingx.com/swap-market"
BASE = "https://open-api.bingx.com/openApi/swap/v3/quote/klines"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def page(period, limit, end):
    query = urlencode(dict(symbol="BTC-USDT", interval=period, limit=limit, endTime=end-1))
    requested=core.now()
    with build_opener(NoRedirect()).open(
        Request(BASE+"?"+query,headers={"Accept":"application/json"}),timeout=5
    ) as r:
        if r.geturl()!=BASE+"?"+query or r.status!=200:
            raise ValueError("REST redirect/status")
        raw=r.read(262145)
    received=core.now()
    if len(raw)>262144 or received-requested>10000:
        raise ValueError("response bound")
    obj=json.loads(raw)
    if type(obj.get("code")) is not int or obj["code"]!=0:
        raise ValueError("REST business code " + str(obj.get("code"))[:20])
    return dict(requested=requested,received=received,end=end,rows=obj["data"])


def main():
    o=Observation()
    lock=threading.RLock()
    stop=threading.Event()
    connected=threading.Event()
    counters=Counter()
    deadline=time.monotonic()+95
    result={"mode":"real public host-only, no publication","ready":False,"publish":False}
    def listen():
        try:
            with connect(URL,open_timeout=10,close_timeout=2,max_size=1048576) as ws:
                with lock:
                    sid=o.opened(ws.send)
                for topic in core.TOPICS:
                    ws.send(json.dumps(dict(id=topic,dataType=topic,reqType="sub")))
                while not stop.is_set() and time.monotonic()<deadline:
                    try:
                        raw=ws.recv(timeout=1)
                    except TimeoutError:
                        continue
                    with lock:
                        if not o.feed(sid,raw):
                            counters["invalid_frame"]+=1
                            break
                        counters["frames"]+=1
                        if o.state=="connected":
                            counters["subscriptions"]=len(o.acks)
                            connected.set()
                with lock:
                    o.closed(sid)
        except Exception as exc:
            counters[type(exc).__name__]+=1
        finally:
            stop.set()

    t=threading.Thread(target=listen,daemon=True)
    t.start()
    try:
        if not connected.wait(20) or stop.is_set():
            raise RuntimeError("WS ready timeout")
        sid=o.generation
        for period in reversed(tuple(STEPS)):
            if stop.is_set() or time.monotonic()+12>deadline:
                raise RuntimeError("session/deadline")
            pair=[]
            anchor=core.boundary(period,core.now())
            for _ in range(2):
                if stop.is_set():
                    raise RuntimeError("WS interrupted")
                pair.append(page(period,500,anchor))
                counters["rest_reads"]+=1
                time.sleep(2.5)
            with lock:
                if not o.reconciled(sid,period,pair):
                    counters["pair_rejected"]+=1
                else:
                    counters["periods_confirmed"]+=1
        with lock:
            captured=o.capture(sid)
            result.update(ready=captured["ready"],reason=captured.get("reason"),
                          subscriptions=len(o.acks),forming=len(o.forming),
                          confirmed=len(o.records),heartbeat=bool(o.last_ping),
                          source=captured.get("quote",{}).get("source"),
                          state=o.status()["state"])
    except Exception as exc:
        result["failure"]=type(exc).__name__
        result["detail"]=str(exc)[:120]
    finally:
        stop.set()
        t.join(timeout=15)
    result["counts"]=dict(counters)
    print(json.dumps(result,ensure_ascii=False))
    return int(not result["ready"])


if __name__=="__main__":
    raise SystemExit(main())
