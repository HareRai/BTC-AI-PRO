"""Strict 120-min *alternative* closed-observation research, never admission.

Separate from tests/check_phase4.py. Record every actual public REST response
used to reconstruct closed observation, and sample the one timestamped trade
socket every second. No reconnect, no simulated quote, no strategy publisher.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import threading
import time

import httpx

from app.archive import boundary
from app.market import Invalid, STEPS, SYMBOL
from app.strategy.config import DEFAULT as STRATEGY
from closed_authority import BUDGET, ClosedAuthority
from closed_authority_online import QuoteWitness, Reader, REST, log, mono, wall

DURATION = 7200000
STEP = 60000
MIN_OBSERVATIONS = 121


def current_quote(q):
    # Capture a single coherent timestamp/receipt/heartbeat under the witness
    # lock. Do not join freshness fields from different market events.
    with q.lock:
        w,e=wall(),mono()
        age=w-q.trade_time
        receipt_age=w-q.receipt
        heartbeat_age=e-q.last_ping
        if q.error or q.stop.is_set() or not q.ack or not q.last_ping or q.ambiguous:
            raise Invalid("quote connection/ambiguity")
        if not 0 <= age <= STRATEGY.freshness:
            raise Invalid("quote strategy freshness")
        if not 0 <= receipt_age <= STRATEGY.freshness or not 0 <= heartbeat_age <= 25000:
            raise Invalid("quote receipt/heartbeat freshness")
        return dict(trade_time=q.trade_time,age_ms=age,messages=q.count,
            older_trade_events=q.older,duplicates=q.duplicates,receipt=q.receipt,
            receipt_age_ms=receipt_age,heartbeat_age_ms=heartbeat_age,
            sample_wall=w,sample_elapsed=e)


def rolling_order(periods):
    # 1m must be acquired in this minute, even at hourly/daily boundaries.
    # All other periods still need their own complete pair in the same window.
    return (["1m"] if "1m" in periods else []) + [i for i in periods if i != "1m"]


class Monitor:
    def __init__(self, quote, path):
        self.quote = quote
        self.path = path
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.error = None
        self.samples = 0
        self.max_age = 0
        self.max_gap = 0
        self.first = self.last = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        due = mono()
        try:
            with self.path.open("x", encoding="utf-8") as out:
                while not self.stop.is_set():
                    sample = current_quote(self.quote)
                    tick = sample["sample_elapsed"]
                    with self.lock:
                        if self.last is not None:
                            gap = tick - self.last
                            if gap > 2000:
                                raise Invalid("quote observation gap")
                            self.max_gap = max(self.max_gap, gap)
                        else:
                            self.first = tick
                        self.last = tick
                        self.samples += 1
                        self.max_age = max(self.max_age, sample["age_ms"])
                    out.write(json.dumps(dict(elapsed=tick,utcMs=sample["sample_wall"],**sample),separators=(",",":"))+"\n")
                    out.flush()
                    due += 1000
                    self.stop.wait(max(0,(due-mono())/1000))
        except Exception as exc:
            with self.lock:
                self.error = str(exc)[:80] if isinstance(exc, Invalid) else type(exc).__name__

    def check(self):
        with self.lock:
            if self.error:
                raise Invalid("quote monitor: " + self.error)
            return dict(samples=self.samples, max_age_ms=self.max_age, max_gap_ms=self.max_gap,
                        first_elapsed=self.first, last_elapsed=self.last)

    def finish(self):
        self.stop.set()
        self.thread.join(timeout=3)
        if self.thread.is_alive():
            raise Invalid("quote monitor did not stop")
        return self.check()


class EvidenceReader(Reader):
    def __init__(self, client, output):
        super().__init__(client)
        self.output = output
        self.total = 0

    def page(self, period, end, deadline):
        self.pace(deadline)
        w,e=wall(),mono()
        if boundary(period,w)!=end:
            raise Invalid("crossed close before read")
        self.requests.append((w,e))
        self.total += 1
        response=self.client.get(REST,params=dict(symbol=SYMBOL,interval=period,limit=500,endTime=end-1))
        r,re=wall(),mono()
        self.last=(w,e,r)
        body=response.content
        if (response.status_code!=200 or len(body)>262144
                or response.headers.get("x-ratelimit-requests-remain")=="0"
                or re-e>10000 or r-w>12000 or re>deadline or boundary(period,r)!=end):
            log("rejected_response",period=period,sequence=self.total,status=response.status_code,
                bytes=len(body),body_sha256=sha256(body).hexdigest(),
                requested=w,received=r,requestedElapsed=e,receivedElapsed=re)
            raise Invalid("REST response/boundary")
        obj=response.json()
        if type(obj.get("code")) is not int or obj["code"]!=0:
            raise Invalid("REST business response")
        item=dict(requested=w,requestedElapsed=e,received=r,receivedElapsed=re,end=end)
        # Public application response body, without headers or credentials.
        self.output.write(json.dumps(dict(sequence=self.total,period=period,**item,
            body=body.decode("utf-8"),body_sha256=sha256(body).hexdigest()),
            ensure_ascii=False,separators=(",",":"))+"\n")
        self.output.flush()
        return {**item,"rows":obj["data"]}


def run(directory):
    phase=wall()%300000
    delay=2000-phase if phase<2000 else 302000-phase if 300000-phase<=BUDGET else 0
    if delay:
        time.sleep(delay/1000)
    q=QuoteWitness()
    q.thread.start()
    monitor=None
    stopped=False
    try:
        o=ClosedAuthority(wall(),mono())
        log("start", mode="alternative_closed_observation_soak",start_wall=o.start[0],
            start_elapsed=o.start[1],initial_budget_ms=BUDGET,duration_ms=DURATION,
            live_ready=False,publish=False)
        with (httpx.Client(timeout=8,follow_redirects=False) as client,
              (directory/"raw-pages.jsonl").open("x",encoding="utf-8") as pages):
            read=EvidenceReader(client,pages)

            def pair(i,deadline):
                p=read.pair(i,deadline)
                at,elapsed=wall(),mono()
                o.update(i,p,at,elapsed)
                log("paired",period=i,end=o.ends[i],sequence=read.total,
                    cutoff=at,elapsed=elapsed,publish=False)

            for i in reversed(tuple(STEPS)):
                pair(i,o.start[1]+BUDGET)
            current_quote(q)
            monitor=Monitor(q,directory/"quote-monitor.jsonl")
            monitor.thread.start()
            until=mono()+2000
            while not monitor.check()["samples"]:
                if mono()>=until:
                    raise Invalid("quote monitor initialization")
                time.sleep(0.025)

            first_elapsed=first_end=None
            for n in range(MIN_OBSERVATIONS):
                if n:
                    target=first_end+n*STEP
                    delay=target+2000-wall()
                    if delay>0:
                        time.sleep(delay/1000)
                    monitor.check()
                    if boundary("1m",wall())!=target:
                        raise Invalid("skipped target minute")
                    missing=o.missing(wall())
                    if "1m" not in missing:
                        raise Invalid("new minute not blocked")
                    log("boundary_blocked",target=target,periods=missing,live_ready=False,publish=False)
                    # No crossing to the next minute or extension of the original
                    # 95-second acquire/request limits. Shorter when necessary.
                    deadline=min(mono()+BUDGET,mono()+target+STEP-wall())
                    for i in rolling_order(missing):
                        pair(i,deadline)
                    if o.ends["1m"]!=target:
                        raise Invalid("wrong target minute")
                initial_quote=current_quote(q)
                at,elapsed=wall(),mono()
                result=o.assess(at,elapsed)
                last=current_quote(q)
                if o.missing(wall()) or last["trade_time"]<initial_quote["trade_time"]:
                    raise Invalid("observation expired during calculation")
                monitor.check()
                if n==0:
                    first_end=o.ends["1m"]
                    first_elapsed=elapsed
                if (o.ends["1m"]!=first_end+n*STEP or result["live_ready"]
                        or result["publish"]):
                    raise Invalid("observation continuity or publication")
                log("observation",number=n+1,elapsed=elapsed,quote=last,monitor=monitor.check(),**result)

            # 121 consecutive closed observations (initial plus 120) and
            # actually at least 7200 sec monitoring; not merely 120 minute labels.
            while mono()<first_elapsed+DURATION:
                monitor.check()
                current_quote(q)
                if o.missing(wall()):
                    raise Invalid("final observation expired")
                time.sleep(min(0.5,max(0,(first_elapsed+DURATION-mono())/1000)))
            final=monitor.finish()
            stopped=True
            duration=mono()-first_elapsed
            if (duration<DURATION or final["samples"]<7199
                    or final["last_elapsed"]-final["first_elapsed"]<DURATION-2000
                    or final["max_gap_ms"]>2000):
                raise Invalid("insufficient continuous quote evidence")
            log("complete",observations=MIN_OBSERVATIONS,duration_ms=duration,
                first_end=first_end,last_end=o.ends["1m"],http_attempts=read.total,
                monitor=final,live_ready=False,publish=False)
    finally:
        if monitor is not None and not stopped:
            monitor.stop.set()
            monitor.thread.join(timeout=3)
        q.stop.set()
        q.thread.join(timeout=4)


if __name__=="__main__":
    try:
        directory=Path(os.environ["AUTHORITY_EVIDENCE_DIR"])
        directory.mkdir(exist_ok=False,parents=True)
        run(directory)
    except Exception as exc:
        log("failed",error=type(exc).__name__,reason=str(exc)[:120] if isinstance(exc,Invalid) else "diagnostic failure",
            live_ready=False,publish=False)
        raise
