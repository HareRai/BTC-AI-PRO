"""Actual 120-minute core admission/strategy rehearsal, NO strategy publication.

Runs the same packed continuous worker used in Android. Raw exchange data,
dual clocks and every checkpoint are preserved for independent replay.
Strict availability remains separate from fail-closed safety: a blocked quote
is never counted as a valid quote or strategy. No reconnect or time extension.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import threading
import time

import httpx
from websockets.sync.client import connect

from app.archive import boundary
from app.market import Invalid, STEPS, SYMBOL
from app.strategy.config import DEFAULT
from check_continuous_observation import SETTINGS
from closed_authority_online import Reader, REST, mono, wall, WS, TRADE
from closed_settlement_policy import settlement_wait
from continuous_observation import ContinuousObservation
from dual_observation import MODE
from phase8_quote_frame_recovery import raw_record, decode

DURATION = 7200000
INTERVAL = 1000
MIN_OBSERVATIONS = 121
READ_BUDGET = 95000
MAX_RUN = DURATION + 2*READ_BUDGET + 60000
MAX_BYTES = 512*1024*1024


class Ledger:
    def __init__(self, path):
        self.out = path.open("x", encoding="utf8")
        self.size = 0

    def write(self, **data):
        line = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n"
        self.size += len(line.encode("utf8"))
        if self.size > MAX_BYTES:
            raise Invalid("raw evidence cap")
        self.out.write(line)
        self.out.flush()


class Socket:
    def __init__(self, path):
        self.ledger = Ledger(path)
        self.lock = threading.Lock()
        self.frames = []
        self.stop = threading.Event()
        self.started = threading.Event()
        self.error = None
        self.start = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        try:
            with connect(WS,open_timeout=10,close_timeout=2,max_size=1048576) as ws:
                with self.lock:
                    self.start = (wall(), mono())
                    self.started.set()
                ws.send(json.dumps(dict(id=TRADE,reqType="sub",dataType=TRADE)))
                while not self.stop.is_set():
                    try:
                        payload = ws.recv(timeout=.25)
                    except TimeoutError:
                        continue
                    with self.lock:
                        w,e=wall(),mono()
                        rec=raw_record(payload)
                        self.ledger.write(event="frame",wall=w,elapsed=e,frame=rec)
                        raw=decode(rec)
                        if len(self.frames)>=4096:
                            raise Invalid("frame queue cap")
                        self.frames.append(dict(wall=w,elapsed=e,raw=raw))
                        if raw=="Ping":
                            ws.send("Pong")
        except Exception as exc:
            with self.lock:
                self.error=type(exc).__name__
                self.ledger.write(event="fault",wall=wall(),elapsed=mono(),reason=self.error)
            self.started.set()

    def snapshot(self, mode, **extra):
        with self.lock:
            if self.error or not self.start:
                raise Invalid("socket fault")
            w,e=wall(),mono()
            if e-self.start[1]>MAX_RUN:
                raise Invalid("run bound")
            p=dict(admissionMode=MODE,session=1,startWall=self.start[0],startElapsed=self.start[1],
                   wall=w,elapsed=e,frames=list(self.frames),**extra)
            if mode=="step":
                self.frames=[]
            return p

    def activate(self, packet):
        with self.lock:
            if self.error or self.frames[:len(packet["frames"])] != packet["frames"]:
                raise Invalid("initial watermark")
            self.frames=self.frames[len(packet["frames"]):]


class PublicReader(Reader):
    def __init__(self, client, path):
        super().__init__(client)
        self.ledger=Ledger(path)
        self.seq=0

    def read(self, name, end, deadline):
        self.pace(deadline)
        w,e=wall(),mono()
        if end is not None and boundary(name,w)!=end:
            raise Invalid("REST close before read")
        self.requests.append((w,e))
        self.seq+=1
        url=REST if end is not None else REST.rsplit("/",1)[0]+"/"+name
        params=dict(symbol=SYMBOL)
        if end is not None:
            params.update(interval=name,endTime=end-1,limit=500)
        if name=="fundingRate":
            params["limit"]=10
            url="https://open-api.bingx.com/openApi/swap/v2/quote/fundingRate"
        elif name in ("contracts","premiumIndex"):
            url="https://open-api.bingx.com/openApi/swap/v2/quote/"+name
        response=self.client.get(url,params=params)
        r,re=wall(),mono()
        self.last=(w,e,r)
        body=response.content
        timing=dict(requested=w,received=r,requestedElapsed=e,receivedElapsed=re)
        self.ledger.write(event="read",sequence=self.seq,name=name,end=end,status=response.status_code,
                          body=body.decode("utf8",errors="strict"),sha256=sha256(body).hexdigest(),**timing)
        if (response.status_code!=200 or len(body)>262144 or
                response.headers.get("x-ratelimit-requests-remain")=="0" or
                not 0<=re-e<=10000 or not 0<=r-w<=12000 or re>deadline or
                (end is not None and boundary(name,r)!=end)):
            raise Invalid("REST response/budget")
        raw=response.json()
        if type(raw.get("code")) is not int or raw["code"]!=0:
            raise Invalid("REST business response")
        return dict(**timing,end=end,rows=raw["data"]) if end is not None else dict(**timing,raw=raw)

    def pair(self, period, deadline):
        self.pace(deadline)
        self.wait(settlement_wait(period,wall()),deadline)
        if period=="1m":
            phase=wall()%60000
            if phase<2000:
                self.wait(2000-phase,deadline)
            elif 60000-phase<=24000:
                self.wait(62000-phase,deadline)
        end=boundary(period,wall())
        return [self.read(period,end,deadline),self.read(period,end,deadline)]

    def refresh(self, need):
        kind,name=need.split(":")
        deadline=mono()+READ_BUDGET
        if kind=="period":
            return dict(kind=kind,name=name,pair=self.pair(name,deadline))
        return dict(kind=kind,name=name,value=self.read(name,None,deadline))


def quote_ok(roll, at):
    o=roll.observation
    if o is None:
        return False
    with roll._clock(at):
        quote=o.item("price")
        return (o.state=="connected" and o.acks=={TRADE} and
                quote.get("source")=="BingX WS" and not quote.get("reason") and
                0<=at-quote["time"]<=DEFAULT.freshness and
                0<=at-quote["received"]<=DEFAULT.freshness and
                0<=at-o.last_ping<=25000)


def public_result(result):
    # Never export private tickets, prices, sizing or calculated orders.
    assert result["publish"] is False
    return {k:v for k,v in result.items() if k!="rehearsal"}


def run(path):
    ledger=Ledger(path/"checkpoints.jsonl")
    phase=wall()%300000
    delay=2000-phase if phase<2000 else 302000-phase if 300000-phase<=READ_BUDGET else 0
    if delay:
        time.sleep(delay/1000)
    socket=Socket(path/"wire.jsonl")
    socket.thread.start()
    try:
        if not socket.started.wait(10) or not socket.start:
            raise Invalid("connect budget")
        roll=ContinuousObservation(dual=True)
        deadline=socket.start[1]+READ_BUDGET
        # Prefix validation uses the actual original admission parser. Wait for
        # the first heartbeat within the existing 25-second budget.
        from live_replay import check_live_prefix
        while True:
            p=socket.snapshot("initial")
            if p["frames"]:
                prefix=check_live_prefix(p)
                if prefix["prefix_ok"]:
                    ledger.write(event="prefix",packet=p,result=prefix)
                    break
                if prefix["reason"] not in ("初始连接心跳缺失或超时","逐笔成交通道订阅未确认"):
                    ledger.write(event="prefix",packet=p,result=prefix)
                    raise Invalid("prefix: "+prefix["reason"])
            if mono()>=min(deadline,socket.start[1]+25000):
                raise Invalid("prefix rejected")
            time.sleep(.1)
        with httpx.Client(timeout=8,follow_redirects=False) as client, ThreadPoolExecutor(1) as pool:
            reader=PublicReader(client,path/"rest.jsonl")
            periods,risk={},{}
            for name in reversed(tuple(STEPS)):
                if name=="1m":
                    for key in ("contracts","premiumIndex","fundingRate"):
                        risk[key]=reader.read(key,None,deadline)
                periods[name]=reader.pair(name,deadline)
            p=socket.snapshot("initial",riskInputs=risk)
            result=roll.start(p,periods,SETTINGS)
            ledger.write(event="initial",packet=p,periods=periods,result=public_result(result))
            if roll.observation is None:
                raise Invalid("initial core admission rejected")
            socket.activate(p)
            pending=None
            prepared=None
            first=None
            due=None
            last_sample=None
            first_minute=None
            minutes=[]
            samples=blocked=0
            blocked_since=None
            while True:
                if pending is not None and pending.done():
                    update=pending.result()
                    pending=None
                else:
                    update=None
                p=socket.snapshot("step",first=roll.next_frame,active=True,updates=[update] if update else [])
                at=wall()
                result=roll.step(p,at)
                ledger.write(event="step",packet=p,observed=at,result=public_result(result))
                if roll.observation is None or mono()-p["elapsed"]>2000:
                    raise Invalid("worker session/handoff")
                if (pending is None and result.get("needs")):
                    pending=pool.submit(reader.refresh,result["needs"][0])
                if not result["ready"] or pending is not None or result.get("needs"):
                    prepared=None
                elif prepared is not None:
                    if at-prepared[0]>8000:
                        raise Invalid("original decision budget")
                    if roll.next_frame>prepared[1]:
                        final_at=wall()
                        final=roll.finalize_private(final_at)
                        ledger.write(event="finalize",observed=final_at,based_on=p["wall"],result=public_result(final))
                        if "independent_candidate" not in final:
                            raise Invalid("incomplete decision")
                        minute=boundary("1m",at)
                        if first is None:
                            first,first_minute,due=p["elapsed"],minute,p["elapsed"]
                        if minutes and minute!=minutes[-1]+60000:
                            raise Invalid("skipped/duplicate strategy minute")
                        minutes.append(minute)
                        print(json.dumps(dict(event="decision",minute=minute,number=len(minutes),
                              elapsed_ms=p["elapsed"]-first,publish=False)),flush=True)
                        prepared=None
                elif not minutes or minutes[-1]!=boundary("1m",at):
                    decision_at=wall()
                    prep=roll.prepare_private(decision_at)
                    ledger.write(event="prepare",observed=decision_at,result=public_result(prep))
                    if not prep.get("prepared"):
                        raise Invalid("original strategy preparation failed")
                    prepared=(decision_at,roll.next_frame)
                if first is not None and p["elapsed"]>=due:
                    q=quote_ok(roll,at)
                    if last_sample is not None and not 0<p["elapsed"]-last_sample<=2000:
                        raise Invalid("one-second sample gap")
                    last_sample=p["elapsed"]
                    samples+=1
                    due=first+samples*INTERVAL
                    if not q:
                        blocked+=1
                        blocked_since=p["elapsed"] if blocked_since is None else blocked_since
                        if result["ready"] or prepared is not None:
                            raise Invalid("unsafe ambiguous/stale quote admission")
                    elif blocked_since is not None:
                        if p["elapsed"]-blocked_since>DEFAULT.freshness:
                            raise Invalid("quote recovery exceeds original freshness")
                        blocked_since=None
                    if blocked_since is not None and p["elapsed"]-blocked_since>=DEFAULT.freshness:
                        raise Invalid("quote unavailable beyond original freshness")
                    ledger.write(event="sample",elapsed=p["elapsed"],observed=at,quote_ready=q,
                                 market_ready=result["ready"],publish=False)
                if first is not None:
                    elapsed=p["elapsed"]-first
                    current_minute=boundary("1m",at)
                    if minutes[-1]<current_minute-60000:
                        raise Invalid("missed closed-minute decision")
                    if (elapsed>=DURATION and len(minutes)>=MIN_OBSERVATIONS and result["ready"]
                            and pending is None and not result.get("needs")):
                        if (samples<7199 or not quote_ok(roll,at)
                                or blocked_since is not None or not result["ready"]):
                            raise Invalid("incomplete 120-minute proof")
                        summary=dict(event="complete",duration_ms=elapsed,decisions=len(minutes),
                                     quote_samples=samples,blocked_quote_samples=blocked,
                                     strict_all_quotes_available=blocked==0,publish=False)
                        ledger.write(**summary)
                        print(json.dumps(summary),flush=True)
                        # Do not claim the old stricter availability criterion
                        # passed when a real transient unavailable sample occurred.
                        return blocked==0
                time.sleep(.5)
    finally:
        socket.stop.set()
        socket.thread.join(timeout=3)


if __name__=="__main__":
    folder=Path(os.environ["DUAL_EVIDENCE"])
    folder.mkdir(parents=True,exist_ok=False)
    if not run(folder):
        raise SystemExit("120-minute safety rehearsal completed; strict quote availability NOT passed")
