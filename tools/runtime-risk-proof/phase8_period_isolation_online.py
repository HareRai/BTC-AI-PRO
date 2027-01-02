"""Actual read-only multi-period isolation research; never live admission.

One diagnostic socket records all eight forming topics and two quote topics.
Forming values enter only PeriodQuarantine, not ClosedAuthority. Strategy
observations use independently paired exact closed REST windows and the
original historical engine. Original strict collector, gates and 120-minute
acceptance are deliberately untouched. No candidate/price/ticket export.
"""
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
from closed_authority import BUDGET, ClosedAuthority
from closed_settlement_policy import MEASURED_SETTLE_MS, MEASURED_SETTLEMENT_PERIODS, settlement_wait, verify_pair_settlement
from cross_period_coherence import require_nested
from phase8_authority_soak import DURATION, MIN_OBSERVATIONS, EvidenceReader, rolling_order
from phase8_period_quarantine import PeriodQuarantine
from phase8_quote_frame_recovery import (ACK, CLOCK_SKEW, FRAME_MAX, HEARTBEAT, TOPICS,
                                        WS, Evidence, Gate, decode, mono, raw_record, wall)

OBSERVATIONS=8  # initial + seven successive 1m boundaries, not a long acceptance
MAX_RUN=600000
# The long isolated experiment is 120 minutes after first valid observation.
# These are evidence/experiment bounds, not longer data/decision timeouts.
LONG_MAX_RUN=DURATION+BUDGET+60000
LONG_FILE_MAX=512*1024*1024
DECISION_BUDGET=8000
SAMPLE_INTERVAL=1000
SAMPLE_GAP=2000
MIN_SAMPLES=7199
SHADOW_TOPICS={SYMBOL+'@kline_'+p:p for p in STEPS}
ALL_TOPICS=(*TOPICS,*SHADOW_TOPICS)


class Book:
    """Protocol and independent namespaces, reused by the offline replayer."""
    def __init__(self,w,e):
        self.start=(w,e)
        self.last=(w,e)
        self.quote=Gate(1,w,e)
        self.shadow=PeriodQuarantine()
        self.acks=set()
        self.epoch=0
        self.last_conflict=False

    def advance(self,w,e,record=None):
        if (w<self.last[0] or e<self.last[1]
                or abs(w-self.start[0]-e+self.start[1])>CLOCK_SKEW):
            raise Invalid('shadow clock')
        if e-self.last[1]>2000 and self.acks==set(SHADOW_TOPICS) and len(self.quote.acks)==2:
            raise Invalid('shadow checkpoint gap')
        self.last=(w,e)
        if e-self.start[1]>ACK and self.acks!=set(SHADOW_TOPICS):
            raise Invalid('shadow ack timeout')
        incident=[]
        if record is None:
            self.quote.advance(w,e)
        else:
            msg=decode(record)
            if msg=='Ping':
                self.quote.advance(w,e,record)
            else:
                obj=json.loads(msg)
                if not isinstance(obj,dict) or type(obj.get('code')) is not int or obj['code']!=0:
                    raise Invalid('shadow business response')
                ack=obj.get('id') if not obj.get('data') else None
                topic=ack if ack is not None else obj.get('dataType')
                if topic in TOPICS:
                    self.quote.advance(w,e,record)
                elif topic in SHADOW_TOPICS:
                    self.quote.advance(w,e)  # no K-line content in quote input
                    if ack is not None:
                        if topic in self.acks:
                            raise Invalid('shadow duplicate ack')
                        self.acks.add(topic)
                    else:
                        if (topic not in self.acks or obj.get('s')!=SYMBOL
                                or not isinstance(obj.get('data'),list) or not obj['data']):
                            raise Invalid('shadow identity/shape')
                        for row in obj['data']:
                            fault=self.shadow.on_row(SHADOW_TOPICS[topic],row,w,e)
                            if fault:
                                incident.append(fault)
                else:
                    raise Invalid('unknown channel')
        if self.quote.error:
            raise Invalid('quote: '+self.quote.error)
        conflict=len(self.quote.trade_prices)>1
        if conflict and not self.last_conflict:
            self.epoch+=1
        self.last_conflict=conflict
        return incident

    def state(self,w,e):
        quote=self.quote.state(w,e)
        witness=(quote['trade']=='quote only' and len(self.acks)==8
                 and self.quote.ping is not None and 0<=e-self.quote.ping<=HEARTBEAT
                 and 0<=e-self.last[1]<=2000
                 and 0<=w-self.last[0]<=2000
                 and abs(w-self.start[0]-e+self.start[1])<=CLOCK_SKEW)
        return dict(quote=quote,shadow=self.shadow.snapshot(),shadow_acks=len(self.acks),
                    quote_witness=witness,quote_epoch=self.epoch,live_ready=False,publish=False)


class StrictQuoteSamples:
    """One-second proof samples, old strict alternative duration/freshness.

    No sample with ambiguous, stale or otherwise unavailable quote is counted
    as success. Raw frame conflicts between samples remain in the full ledger.
    """
    def __init__(self):
        self.first=self.last=None
        self.count=self.max_gap=0

    def due(self,e):
        return self.first is None or e>=self.first+self.count*SAMPLE_INTERVAL

    def add(self,e,state):
        if not state['quote_witness'] or not self.due(e):
            raise Invalid('long quote sample unavailable/early')
        if self.first is None:
            self.first=e
        else:
            gap=e-self.last
            if not 0<gap<=SAMPLE_GAP:
                raise Invalid('long quote sample gap')
            self.max_gap=max(self.max_gap,gap)
        self.last=e
        self.count+=1

    def complete(self,e):
        if (self.first is None or self.count<MIN_SAMPLES or e-self.first<DURATION
                or self.last-self.first<DURATION-SAMPLE_GAP or not 0<=e-self.last<=SAMPLE_GAP):
            raise Invalid('insufficient actual 120-minute quote proof')
        return dict(samples=self.count,first_elapsed=self.first,last_elapsed=self.last,
                    max_gap_ms=self.max_gap,duration_ms=e-self.first)


class Capture:
    def __init__(self,path,long_run=False):
        self.lock=threading.Lock()
        self.stop=threading.Event()
        self.error=None
        self.long_run=long_run
        self.max_run=LONG_MAX_RUN if long_run else MAX_RUN
        self.observations=MIN_OBSERVATIONS if long_run else OBSERVATIONS
        self.out=Evidence(path,max_bytes=LONG_FILE_MAX) if long_run else Evidence(path)
        self.monitor=StrictQuoteSamples() if long_run else None
        self.monitor_active=False
        w,e=wall(),mono()
        self.book=Book(w,e)
        self.out.write('start',w,e,topics=ALL_TOPICS,max_run=self.max_run,
                       observations=self.observations,close_settle_ms=MEASURED_SETTLE_MS,
                       close_settle_periods=MEASURED_SETTLEMENT_PERIODS,
                       **({'required_duration_ms':DURATION} if long_run else {}),
                       live_ready=False,publish=False)
        self.thread=threading.Thread(target=self.run,daemon=True)

    def run(self):
        try:
            with connect(WS,open_timeout=12,close_timeout=2,max_size=FRAME_MAX) as ws:
                for topic in ALL_TOPICS:
                    ws.send(json.dumps(dict(id=topic,reqType='sub',dataType=topic)))
                while not self.stop.is_set():
                    if mono()-self.book.start[1]>=self.max_run:
                        raise Invalid('research bound')
                    try:
                        payload=ws.recv(timeout=0.25)
                    except TimeoutError:
                        payload=None
                    with self.lock:
                        w,e=wall(),mono()
                        raw=raw_record(payload) if payload is not None else None
                        try:
                            incidents=self.book.advance(w,e,raw)
                        except Exception:
                            if raw is not None:
                                self.out.write('rejected_frame',w,e,frame=raw,
                                               live_ready=False,publish=False)
                            raise
                        state=self.book.state(w,e)
                        self.out.write('frame' if raw is not None else 'tick',w,e,
                                       **({'frame':raw} if raw is not None else {}),
                                       incidents=incidents,state=state)
                        if self.monitor_active and self.monitor.due(e):
                            self.sample_locked(w,e,state)
                        if raw is not None and decode(raw)=='Ping':
                            ws.send('Pong')
        except Exception as exc:
            with self.lock:
                self.error=str(exc)[:100] if isinstance(exc,Invalid) else type(exc).__name__
                self.out.write('fault',wall(),mono(),reason=self.error,live_ready=False,publish=False)

    def sample_locked(self,w,e,state):
        # Called only under the same lock as frame ingestion. Record even an
        # invalid sample before failing so the raw first failure is auditable.
        self.out.write('quote_sample',w,e,state=state,live_ready=False,publish=False)
        self.monitor.add(e,state)

    def finish_monitor(self,authority,target):
        with self.lock:
            self.check()
            w,e=wall(),mono()
            if authority.missing(w) or boundary('1m',w)!=target:
                raise Invalid('long final observation expired')
            stats=self.monitor.complete(e)
            state=self.book.state(w,e)
            if not state['quote_witness']:
                raise Invalid('long final quote unavailable')
            self.monitor_active=False
            self.out.write('monitor_complete',w,e,state=state,stats=stats,
                           live_ready=False,publish=False)
            return stats

    def note(self,event,**fields):
        with self.lock:
            self.check()
            w,e=wall(),mono()
            state=self.book.state(w,e)
            self.out.write(event,w,e,state=state,**fields)
            return w,e,state

    def observe(self,authority,number,target,assessed_at,result_elapsed,epoch,deadline):
        # Recheck under the same ledger lock used by the WS receiver, so a
        # conflict between the result receipt and this observation is not
        # counted as an eligible observation. This never publishes a strategy.
        with self.lock:
            self.check()
            w,e=wall(),mono()
            st=self.book.state(w,e)
            eligible=(st['quote_witness'] and st['quote_epoch']==epoch
                      and e<=deadline and not authority.missing(w)
                      and boundary('1m',w)==target)
            if eligible:
                self.out.write('observation',w,e,number=number,target=target,
                               assessed_at=assessed_at,decision_elapsed=result_elapsed,
                               original_live_ready=False,publish=False,state=st)
                if self.long_run and number==1:
                    self.monitor_active=True
                    self.sample_locked(w,e,st)
            else:
                self.out.write('observation_blocked',w,e,number=number,target=target,
                               reason='observation receipt evidence changed',state=st)
            return eligible

    def check(self):
        if self.error or not self.thread.is_alive():
            raise Invalid('research transport: '+(self.error or 'stopped'))

    def paired(self,period,pair,records,cutoff,elapsed,sequence,end):
        with self.lock:
            self.check()
            released=self.book.shadow.confirmed(period,pair,records,cutoff,elapsed)
            w,e=wall(),mono()
            self.out.write('paired',w,e,period=period,sequence=sequence,end=end,
                           cutoff=cutoff,cutoff_elapsed=elapsed,released=released,
                           state=self.book.state(w,e))

    def finish(self,success):
        self.stop.set();self.thread.join(timeout=4)
        if self.thread.is_alive():
            raise Invalid('capture did not stop')
        with self.lock:
            w,e=wall(),mono()
            self.out.write('end',w,e,success=success and not self.error,
                           state=self.book.state(w,e),live_ready=False,publish=False)
            self.out.out.close()
        if self.error:
            raise Invalid('capture fault: '+self.error)


def run(directory,*,long_run=False):
    # Original initial alignment and acquisition budget; not a larger timeout.
    phase=wall()%300000
    delay=2000-phase if phase<2000 else 302000-phase if 300000-phase<=BUDGET else 0
    if delay:
        time.sleep(delay/1000)
    q=Capture(directory/'shadow-ledger.jsonl',long_run=long_run)
    q.thread.start()
    success=False
    try:
        o=ClosedAuthority(wall(),mono())
        q.note('authority_start',start_wall=o.start[0],start_elapsed=o.start[1])
        with (httpx.Client(timeout=8,follow_redirects=False) as client,
              (directory/'raw-pages.jsonl').open('x',encoding='utf-8') as pages):
            read=EvidenceReader(client,pages)

            def pair(period,deadline):
                # Wait before the first request, inside the same deadline
                # and original global pacing. Never retry a rejected pair.
                read.pace(deadline)
                delay=settlement_wait(period,wall())
                if delay:
                    read.wait(delay,deadline)
                raw=read.pair(period,deadline)
                verify_pair_settlement(period,raw)
                w,e=wall(),mono()
                o.update(period,raw,w,e)
                q.paired(period,raw,o.records[period],w,e,read.total,o.ends[period])

            for i in reversed(tuple(STEPS)):
                pair(i,o.start[1]+BUDGET)
            first_end=o.ends['1m']
            passed=0
            for n in range(q.observations):
                target=first_end+n*60000
                if n:
                    delay=target+2000-wall()
                    if delay>0:
                        time.sleep(delay/1000)
                    if boundary('1m',wall())!=target:
                        raise Invalid('skipped target minute')
                    missing=o.missing(wall())
                    if '1m' not in missing:
                        raise Invalid('new minute must block')
                    q.note('boundary_blocked',target=target,periods=missing)
                    deadline=min(mono()+BUDGET,mono()+target+60000-wall())
                    for i in rolling_order(missing):
                        pair(i,deadline)
                if o.missing(wall()) or o.ends['1m']!=target:
                    raise Invalid('not all latest closed pairs')
                deadline=min(mono()+DECISION_BUDGET,mono()+target+60000-wall())
                before=None
                while mono()<deadline:
                    w,e,st=q.note('decision_checkpoint',number=n+1,target=target,deadline=deadline)
                    if st['quote_witness']:
                        before=(w,e,st)
                        break
                    time.sleep(.05)
                if before is None:
                    q.note('observation_blocked',number=n+1,target=target,reason='quote unavailable')
                    if long_run:
                        raise Invalid('long quote unavailable')
                    continue
                w,e,st=before
                coherence=require_nested(o.records,w)
                result=o.assess(w,e)
                w2,e2,last=q.note('decision_result',number=n+1,target=target,assessed_at=w,
                                   assessed_elapsed=e,result=result,coherence=coherence,deadline=deadline)
                eligible=(last['quote_witness'] and last['quote_epoch']==st['quote_epoch']
                          and e2<=deadline and not o.missing(w2)
                          and boundary('1m',w2)==target)
                if not eligible:
                    q.note('observation_blocked',number=n+1,target=target,reason='decision evidence changed')
                    if long_run:
                        raise Invalid('long decision evidence changed')
                    continue
                # This is independent closed research, even when all pairs and
                # quote are current. A forming incident never authorizes or
                # releases a live action; the original strict gate is unchanged.
                if q.observe(o,n+1,target,w,e2,st['quote_epoch'],deadline):
                    passed+=1
                elif long_run:
                    raise Invalid('long observation receipt rejected')
            if long_run and passed!=q.observations:
                raise Invalid('one or more research observations blocked')
            monitored={}
            if long_run:
                if q.monitor.first is None:
                    raise Invalid('missing first long observation')
                while mono()<q.monitor.first+DURATION:
                    with q.lock:
                        q.check()
                        if o.missing(wall()):
                            raise Invalid('long final observation expired')
                    time.sleep(min(.25,max(0,(q.monitor.first+DURATION-mono())/1000)))
                monitored=q.finish_monitor(o,first_end+(q.observations-1)*60000)
            _,_,summary=q.note('summary',completed_observations=passed,required=q.observations,
                              http_attempts=read.total,first_end=first_end,last_end=o.ends['1m'],
                              **({'monitor':monitored} if long_run else {}))
            if passed!=q.observations:
                raise Invalid('one or more research observations blocked')
            if not summary['shadow']['rollbacks']:
                raise Invalid('no natural forming rollback; isolation inconclusive')
            success=True
            print(json.dumps(dict(event='complete',observations=passed,**summary),ensure_ascii=False),flush=True)
    finally:
        q.finish(success)


if __name__=='__main__':
    directory=Path(os.environ['PERIOD_ISOLATION_EVIDENCE'])
    directory.mkdir(parents=True,exist_ok=False)
    try:
        run(directory)
    except Exception as exc:
        print(json.dumps(dict(event='research_failed',error=type(exc).__name__,
                             reason=str(exc)[:120] if isinstance(exc,Invalid) else 'diagnostic fault',
                             live_ready=False,publish=False)),flush=True)
        raise
