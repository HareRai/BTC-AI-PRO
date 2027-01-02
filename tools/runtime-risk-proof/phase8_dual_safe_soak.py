"""120-minute *safety and bounded recovery* proof, distinct from strict availability.

Actual public BingX only. Original admission, read, quote and decision budgets.
No private ticket, storage write, executable strategy or publication. A natural
wire end destroys the worker, waits the original native quiet period, and
requires all-new evidence. No retry for protocol, integrity or REST failure.
"""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

import httpx

from app.archive import boundary
from app.market import Invalid, STEPS
from app.strategy.config import DEFAULT
from check_continuous_observation import SETTINGS
from closed_authority_online import mono, wall
from continuous_observation import ContinuousObservation
from live_replay import check_live_prefix
from phase8_dual_live_soak import DURATION, INTERVAL, Ledger, PublicReader, READ_BUDGET, public_result, quote_ok
from phase8_dual_reconnect import RecoverySocket, QUIET, close_and_probe, safe_window
from phase8_quote_frame_recovery import decode
from replay_dual_live_soak import lines

RETRY_LIMIT = 3
WAKE_WINDOW = 10000
WIRE_ENDS = {"ConnectionClosedOK", "ConnectionClosedError"}


class WireEnded(Invalid):
    pass


class SafetySocket(RecoverySocket):
    def check(self):
        with self.lock:
            error = self.error
        if error in WIRE_ENDS:
            raise WireEnded(error)
        if error:
            raise Invalid("terminal socket error: "+error)

    def snapshot(self, mode, **extra):
        self.check()
        try:
            return super().snapshot(mode, **extra)
        except Invalid:
            self.check()
            raise


class SafetyReader(PublicReader):
    def __init__(self, client, path, socket):
        super().__init__(client,path)
        self.socket = socket

    def pace(self, deadline):
        self.socket.check()
        super().pace(deadline)
        self.socket.check()


class Coverage:
    """Shared accounting contract; replay derives its own input from raw data."""
    def __init__(self):
        self.first = self.first_wall = None
        self.last_sample = self.due = self.bad_since = None
        self.decisions = []
        self.gaps = []
        self.open_gap = None
        self.samples = self.blocked = self.joint = 0

    def point(self, e, w):
        if self.first is not None:
            assert abs((w-self.first_wall)-(e-self.first)) <= 500, "dual clock continuity"

    def decision(self, p, observed):
        e,w = p["elapsed"],p["wall"]
        if self.first is None:
            self.first,self.first_wall = e,w
            self.due=e
        self.point(e,w)
        if self.open_gap is not None:
            assert e >= self.open_gap["fault_elapsed"], "recovery before fault"
            self.open_gap.update(recovery_elapsed=e,recovery_wall=w,
                                 outage_ms=e-self.open_gap["fault_elapsed"])
            self.gaps.append(self.open_gap)
            self.open_gap=None
            self.last_sample=self.bad_since=None
            self.due=e
        minute=boundary("1m",observed)
        assert not self.decisions or minute>self.decisions[-1], "duplicate or reversed minute"
        if self.decisions:
            for missing in range(self.decisions[-1]+60000,minute,60000):
                assert self.interrupted_minute(missing), "missed closed-minute decision outside recovery"
        self.decisions.append(minute)

    def interrupted_minute(self, minute):
        return any(g["fault_wall"]<minute+60000 and g["recovery_wall"]>minute for g in self.gaps)

    def sample_due(self,p):
        return self.first is not None and self.open_gap is None and p["elapsed"]>=self.due

    def sample(self,p,quote,market):
        e,w=p["elapsed"],p["wall"]
        self.point(e,w)
        assert self.sample_due(p)
        assert self.last_sample is None or 0<e-self.last_sample<=2000, "one-second sample gap"
        self.last_sample=e
        self.due+=INTERVAL
        self.samples+=1
        self.joint+=int(market)
        if not quote:
            assert not market, "unsafe quote joint readiness"
            self.blocked+=1
            self.bad_since=e if self.bad_since is None else self.bad_since
            assert e-self.bad_since<DEFAULT.freshness, "quote unavailable beyond original freshness"
        elif self.bad_since is not None:
            assert e-self.bad_since<=DEFAULT.freshness, "quote recovery exceeded original freshness"
            self.bad_since=None

    def fault(self, fault, ended, ended_wall, attempt):
        assert self.first is not None and self.open_gap is None and self.last_sample is not None
        self.point(fault["elapsed"],fault["wall"])
        self.point(ended,ended_wall)
        # No unaccounted gap before the actual recorded natural wire closure.
        assert 0<=fault["elapsed"]-self.last_sample<=2000, "unobserved pre-fault gap"
        assert fault["reason"] in WIRE_ENDS and ended>=fault["elapsed"]
        assert 1<=attempt<=RETRY_LIMIT and attempt==len(self.gaps)+1
        self.open_gap=dict(attempt=attempt,cause=fault["reason"],
                           fault_wall=fault["wall"],fault_elapsed=fault["elapsed"],
                           cleanup_elapsed=ended,cleanup_wall=ended_wall,not_before=ended+(QUIET<<(attempt-1)))
        self.bad_since=None
        return dict(self.open_gap)

    def complete(self,p,quote,market):
        e,w=p["elapsed"],p["wall"]
        self.point(e,w)
        assert self.open_gap is None and self.bad_since is None
        assert DURATION<=e-self.first<=DURATION+2000, "fixed two-hour measurement bound"
        assert quote and market and 0<=e-self.last_sample<=2000
        now=boundary("1m",w)
        for m in range(self.decisions[-1]+60000,now,60000):
            assert self.interrupted_minute(m), "unobserved complete minute"
        outage=sum(g["outage_ms"] for g in self.gaps)
        assert self.samples >= (e-self.first-outage)//1000-2*(1+len(self.gaps))
        all_minutes=set(range(self.decisions[0], now,60000))
        missed=sorted(all_minutes-set(self.decisions))
        assert all(self.interrupted_minute(m) for m in missed)
        return dict(safety_pass=True, original_strict_pass_claimed=False, publish=False,
                    duration_ms=e-self.first, decisions=len(self.decisions),
                    missed_complete_minutes=missed, quote_samples=self.samples,
                    blocked_quote_samples=self.blocked, joint_ready_samples=self.joint,
                    quote_only_samples=self.samples-self.blocked-self.joint,
                    outage_ms=outage, gaps=self.gaps,
                    end_joint_ready=True)


def assert_cleared(roll,p,at):
    if p is None:
        roll.close()
        assert roll.observation is None
        return None
    return close_and_probe(roll,p,at)


def real_fault(path):
    last=None
    for row in lines(path):
        last=row
    assert last and last["event"]=="fault" and last["reason"] in WIRE_ENDS
    return last


def session(folder,sid,log,cov,claim,claim_wall):
    work=folder/str(sid)
    work.mkdir()
    safe_window()
    if cov.first is not None and mono()-cov.first>=DURATION:
        raise Invalid("recovery cannot complete within fixed 120 minutes")
    sock=SafetySocket(work/"wire.jsonl",sid)
    roll=ContinuousObservation(dual=True)
    sock.thread.start()
    p=pending=None
    result=None
    completed=False
    faulted=False
    entered=False
    try:
        if not sock.started.wait(10) or sock.start is None:
            sock.check()
            raise Invalid("connect budget")
        cov.point(claim,claim_wall)
        cov.point(sock.start[1],sock.start[0])
        log.write(event="session",session=sid,claim=claim,claim_wall=claim_wall,
                  startWall=sock.start[0],startElapsed=sock.start[1])
        deadline=sock.start[1]+READ_BUDGET
        while True:
            packet=sock.snapshot("initial")
            if packet["frames"]:
                prefix=check_live_prefix(packet)
                if prefix["prefix_ok"]:
                    log.write(event="prefix",packet=packet,result=prefix)
                    break
                if prefix["reason"] not in ("初始连接心跳缺失或超时","逐笔成交通道订阅未确认"):
                    raise Invalid("prefix: "+prefix["reason"])
            if mono()>=min(deadline,sock.start[1]+25000):
                raise Invalid("prefix rejected")
            time.sleep(.1)
        with httpx.Client(timeout=8,follow_redirects=False) as client,ThreadPoolExecutor(1) as pool:
            reader=SafetyReader(client,work/"rest.jsonl",sock)
            periods,risk={},{}
            try:
                for name in reversed(tuple(STEPS)):
                    if name=="1m":
                        for key in ("contracts","premiumIndex","fundingRate"):
                            risk[key]=reader.read(key,None,deadline)
                    periods[name]=reader.pair(name,deadline)
                p=sock.snapshot("initial",riskInputs=risk)
                result=roll.start(p,periods,SETTINGS)
                log.write(event="initial",packet=p,periods=periods,result=public_result(result))
                assert roll.observation is not None
                sock.activate(p)
                prepared=None
                initial_end=mono()
                while True:
                    sock.check()
                    if pending is not None and pending.done():
                        update,pending=pending.result(),None
                    else:
                        update=None
                    packet=sock.snapshot("step",first=roll.next_frame,active=True,updates=[update] if update else [])
                    at=wall()
                    result=roll.step(packet,at)
                    p=packet
                    log.write(event="step",packet=p,observed=at,result=public_result(result))
                    if roll.observation is None or mono()-p["elapsed"]>2000:
                        raise Invalid("worker session/handoff")
                    sock.check()
                    quote=quote_ok(roll,at)
                    assert quote or not result["ready"]
                    if pending is None and result.get("needs"):
                        pending=pool.submit(reader.refresh,result["needs"][0])
                    eligible=result["ready"] and pending is None and not result.get("needs")
                    if not eligible:
                        prepared=None
                    elif prepared is not None:
                        if at-prepared[0]>8000:
                            raise Invalid("original decision budget")
                        if roll.next_frame>prepared[1]:
                            final_at=wall()
                            final=roll.finalize_private(final_at)
                            sock.check()
                            log.write(event="finalize",observed=final_at,result=public_result(final),based_on=p["wall"])
                            assert "independent_candidate" in final
                            cov.decision(p,at)
                            entered=True
                            print(json.dumps(dict(event="decision",session=sid,number=len(cov.decisions),
                                                  elapsed_ms=p["elapsed"]-cov.first,publish=False)),flush=True)
                            prepared=None
                    elif not cov.decisions or cov.decisions[-1]!=boundary("1m",at):
                        prep_at=wall()
                        prep=roll.prepare_private(prep_at)
                        sock.check()
                        log.write(event="prepare",observed=prep_at,result=public_result(prep))
                        assert prep.get("prepared")
                        prepared=(prep_at,roll.next_frame)
                    if cov.sample_due(p):
                        sock.check()
                        cov.sample(p,quote,result["ready"])
                        log.write(event="sample",elapsed=p["elapsed"],observed=at,quote_ready=quote,
                                  market_ready=result["ready"],publish=False)
                    if not entered and mono()-initial_end>120000:
                        raise Invalid("new session did not obtain independent decision")
                    if cov.first is not None:
                        elapsed=p["elapsed"]-cov.first
                        if cov.open_gap is None and cov.decisions[-1]<boundary("1m",at)-60000:
                            raise Invalid("missed closed-minute decision")
                        if elapsed>=DURATION:
                            summary=cov.complete(p,quote,eligible)
                            assert entered and pending is None
                            sock.check()
                            log.write(event="complete",summary=summary)
                            completed=True
                            print(json.dumps(summary),flush=True)
                            return summary
                    time.sleep(.5)
            except WireEnded:
                # Destroy same-session state before waiting for the sole REST
                # task to end. Never silently discard a non-wire REST failure.
                faulted=True
                at=wall()
                cleared=assert_cleared(roll,p,at)
                log.write(event="invalidate",session=sid,observed=at,result=cleared)
                if pending is not None:
                    try:
                        abandoned=pending.result()
                        log.write(event="abandoned",session=sid,update=abandoned)
                    except WireEnded as exc:
                        log.write(event="abandoned_wire",session=sid,reason=str(exc))
                if not entered:
                    raise Invalid("new-session failure before independent admission")
                raise
    except WireEnded:
        if not faulted or not entered:
            raise Invalid("wire failure before established session")
    finally:
        roll.close()
        sock.stop.set()
        sock.thread.join(timeout=3)
        if sock.thread.is_alive():
            raise Invalid("old transport not terminated")
    assert not completed and entered
    fault=real_fault(work/"wire.jsonl")
    ended=mono()
    gap=cov.fault(fault,ended,wall(),sid)
    log.write(event="outage",session=sid,fault=fault,plan=gap)
    print(json.dumps(dict(event="outage",**gap)),flush=True)
    return None


def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    log=Ledger(folder/"timeline.jsonl")
    cov=Coverage()
    for sid in range(1,RETRY_LIMIT+2):
        if cov.open_gap is not None:
            target=cov.open_gap["not_before"]
            if target>=cov.first+DURATION:
                raise Invalid("reconnect cooldown exceeds test endpoint")
            while mono()<target:
                time.sleep(max(0,min(.5,(target-mono())/1000)))
            claim=mono()
            assert target<=claim<=target+WAKE_WINDOW
        else:
            claim=mono()
        result=session(folder,sid,log,cov,claim,wall())
        if result is not None:
            return
        if sid>RETRY_LIMIT:
            raise Invalid("reconnect budget exhausted")
    raise Invalid("reconnect budget exhausted")


class Raw:
    """Read-only original wire/body verification, one independent session."""
    def __init__(self,work,start):
        self.wires=iter(lines(work/"wire.jsonl"))
        self.reads=iter(lines(work/"rest.jsonl"))
        self.seq=0
        self.start=start
        self.last=None
        self.quota=deque()

    def frames(self,p):
        assert p["session"]==self.start["session"]
        for f in p["frames"]:
            r=next(self.wires)
            assert r["event"]=="frame" and f==dict(wall=r["wall"],elapsed=r["elapsed"],raw=decode(r["frame"]))

    def read(self,r):
        self.seq+=1
        assert r["event"]=="read" and r["sequence"]==self.seq and r["status"]==200
        assert sha256(r["body"].encode()).hexdigest()==r["sha256"]
        b=json.loads(r["body"])
        assert type(b["code"]) is int and b["code"]==0
        w,e=r["requested"],r["requestedElapsed"]
        assert w>=self.start["startWall"] and e>=self.start["startElapsed"]
        assert 0<=r["received"]-w<=12000 and 0<=r["receivedElapsed"]-e<=10000
        if self.last:
            assert w-self.last[0]>=3500 and e-self.last[1]>=3500
        while self.quota and w-self.quota[0][0]>=READ_BUDGET and e-self.quota[0][1]>=READ_BUDGET:
            self.quota.popleft()
        assert len(self.quota)<19
        self.quota.append((w,e))
        self.last=(w,e)
        return b

    def page(self,name,p,end):
        r=next(self.reads)
        b=self.read(r)
        assert r["name"]==name and r["end"]==end
        assert all(r[k]==p[k] for k in ("requested","received","requestedElapsed","receivedElapsed"))
        assert (b==p["raw"] if end is None else b["data"]==p["rows"])

    def update(self,u):
        if u["kind"]=="period":
            for page in u["pair"]:
                self.page(u["name"],page,page["end"])
        else:
            self.page(u["name"],u["value"],None)

    def finish(self,p, fault=None,cleanup=None):
        # The only permitted unconsumed data: trailing actual wire frames or
        # one incomplete in-flight refresh, discarded on a proven wire end.
        found=None
        for r in self.wires:
            assert r["elapsed"]>=p["elapsed"] and found is None
            if r["event"]=="fault":
                found=r
            else:
                assert r["event"]=="frame"
                decode(r["frame"])
        assert found==fault
        if fault and self.last:
            assert self.last[1]<=fault["elapsed"], "new read after wire end"
        tail=list(self.reads)
        assert len(tail)<=2 if fault else not tail
        for r in tail:
            self.read(r)
            assert r["requestedElapsed"]<=fault["elapsed"] and r["receivedElapsed"]<=cleanup


def replay(folder):
    cov=Coverage()
    sid=0
    raw=roll=prefix=p=last=None
    summary=None
    invalidated=False
    admitted=False
    last_decision_at=None
    for row in lines(folder/"timeline.jsonl"):
        kind=row["event"]
        assert summary is None
        if kind=="session":
            assert raw is None
            sid+=1
            assert row["session"]==sid
            if cov.open_gap:
                g=cov.open_gap
                assert g["not_before"]<=row["claim"]<=g["not_before"]+WAKE_WINDOW
                assert row["startElapsed"]>=row["claim"] and row["startElapsed"]>=g["not_before"]
                cov.point(row["claim"],row["claim_wall"])
                cov.point(row["startElapsed"],row["startWall"])
            raw=Raw(folder/str(sid),row)
            roll=ContinuousObservation(dual=True)
            prefix=p=last=None
            invalidated=False
            admitted=False
            last_decision_at=None
        elif kind=="prefix":
            assert prefix is None and not invalidated
            prefix=row["packet"]
            assert all(prefix[k]==raw.start[k] for k in ("session","startWall","startElapsed"))
            assert check_live_prefix(prefix)==row["result"] and row["result"]["prefix_ok"]
        elif kind=="initial":
            assert prefix is not None and p is None
            p=row["packet"]
            assert all(prefix[k]==p[k] for k in ("session","startWall","startElapsed","admissionMode"))
            assert p["frames"][:len(prefix["frames"])]==prefix["frames"]
            raw.frames(p)
            for name in reversed(tuple(STEPS)):
                if name=="1m":
                    for key in ("contracts","premiumIndex","fundingRate"):
                        raw.page(key,p["riskInputs"][key],None)
                for page in row["periods"][name]:
                    raw.page(name,page,page["end"])
            assert raw.seq==19
            assert public_result(roll.start(p,row["periods"],SETTINGS))==row["result"]
            assert roll.observation is not None
        elif kind=="step":
            assert not invalidated and p is not None
            if last and cov.sample_due(p) and cov.last_sample!=p["elapsed"]:
                raise Invalid("omitted required checkpoint sample")
            p=row["packet"]
            raw.frames(p)
            for u in p["updates"]:
                raw.update(u)
            at=row["observed"]
            result=roll.step(p,at)
            assert public_result(result)==row["result"] and roll.observation is not None
            assert quote_ok(roll,at) or not result["ready"]
            last=(at,result)
        elif kind=="prepare":
            assert not invalidated and last and last[1]["ready"] and not last[1].get("needs")
            assert public_result(roll.prepare_private(row["observed"]))==row["result"] and row["result"]["prepared"]
        elif kind=="finalize":
            assert not invalidated and last and last[1]["ready"] and not last[1].get("needs")
            assert p["wall"]==row["based_on"]
            result=roll.finalize_private(row["observed"])
            assert public_result(result)==row["result"] and "independent_candidate" in result
            cov.decision(p,last[0])
            admitted=True
            last_decision_at=row["observed"]
        elif kind=="sample":
            assert not invalidated and last
            at,result=last
            q=quote_ok(roll,at)
            assert (p["elapsed"],at,q,result["ready"],False)==(row["elapsed"],row["observed"],row["quote_ready"],row["market_ready"],row["publish"])
            cov.sample(p,q,result["ready"])
        elif kind=="invalidate":
            assert not invalidated and row["session"]==sid
            assert assert_cleared(roll,p,row["observed"])==row["result"]
            invalidated=True
        elif kind=="abandoned":
            assert invalidated and row["session"]==sid
            raw.update(row["update"])
        elif kind=="abandoned_wire":
            assert invalidated and row["session"]==sid and row["reason"] in WIRE_ENDS
        elif kind=="outage":
            assert invalidated and admitted and p and row["session"]==sid
            fault=row["fault"]
            assert last_decision_at<=fault["wall"]
            raw.finish(p,fault,row["plan"]["cleanup_elapsed"])
            assert cov.fault(fault,row["plan"]["cleanup_elapsed"],row["plan"]["cleanup_wall"],sid)==row["plan"]
            raw=roll=None
        elif kind=="complete":
            assert not invalidated and admitted and last and raw and (not cov.sample_due(p) or cov.last_sample==p["elapsed"])
            at,result=last
            summary=cov.complete(p,quote_ok(roll,at),result["ready"] and not result.get("needs"))
            assert summary==row["summary"]
            raw.finish(p)
        else:
            raise Invalid("unknown timeline event")
    assert summary is not None and sid==1+len(cov.gaps)
    return summary


if __name__=="__main__":
    if len(sys.argv)==2:
        print(json.dumps(replay(Path(sys.argv[1])),ensure_ascii=False),flush=True)
    else:
        run(Path(os.environ["SAFE_EVIDENCE"]))
