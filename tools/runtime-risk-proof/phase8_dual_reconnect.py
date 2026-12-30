"""Two real BingX dual admissions across a controlled local transport shutdown.

Separate diagnostic, never a 120-minute pass, Android lifecycle pass, or publisher.
Use original limits; do not renew old evidence during the native 300s quiet period.
"""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import httpx

from app.market import Invalid, STEPS
from check_continuous_observation import SETTINGS
from closed_authority_online import mono, wall
from continuous_observation import ContinuousObservation
from live_replay import check_live_prefix
from phase8_dual_live_soak import Ledger, PublicReader, Socket, READ_BUDGET, public_result, quote_ok
from phase8_quote_frame_recovery import decode
from replay_dual_live_soak import lines

QUIET = 300000  # RollingReconnectPolicy.QUIET_MS; verified separately on JVM.


class RecoverySocket(Socket):
    def __init__(self, path, session):
        super().__init__(path)
        self.session = session

    def snapshot(self, mode, **extra):
        result = super().snapshot(mode, **extra)
        result["session"] = self.session
        return result


def safe_window():
    phase = wall() % 300000
    delay = 2000-phase if phase < 2000 else 302000-phase if 300000-phase <= READ_BUDGET else 0
    if delay:
        time.sleep(delay/1000)


def close_and_probe(roll, p, at):
    roll.close()
    stale = dict(p, active=False, frames=[], updates=[])
    out = [roll.step(stale, at), roll.prepare_private(at), roll.finalize_private(at)]
    assert all(not r["ready"] and not r["publish"] and not r.get("prepared")
               and "rehearsal" not in r and "independent_candidate" not in r for r in out)
    assert roll.observation is None and roll.identity is None and roll.risk is None
    return out


def acquire(folder, sid):
    folder.mkdir()
    ledger = Ledger(folder/"checkpoints.jsonl")
    safe_window()
    socket = RecoverySocket(folder/"wire.jsonl", sid)
    socket.thread.start()
    roll = ContinuousObservation(dual=True)
    try:
        if not socket.started.wait(10) or socket.start is None:
            raise Invalid("connect budget")
        deadline = socket.start[1]+READ_BUDGET
        while True:
            p = socket.snapshot("initial")
            if p["frames"]:
                prefix = check_live_prefix(p)
                if prefix["prefix_ok"]:
                    ledger.write(event="prefix", packet=p, result=prefix)
                    break
                if prefix["reason"] not in ("初始连接心跳缺失或超时", "逐笔成交通道订阅未确认"):
                    raise Invalid("prefix: "+prefix["reason"])
            if mono() >= min(deadline, socket.start[1]+25000):
                raise Invalid("prefix rejected")
            time.sleep(.1)
        with httpx.Client(timeout=8, follow_redirects=False) as client, ThreadPoolExecutor(1) as pool:
            reader = PublicReader(client, folder/"rest.jsonl")
            periods, risk = {}, {}
            for name in reversed(tuple(STEPS)):
                if name == "1m":
                    for key in ("contracts", "premiumIndex", "fundingRate"):
                        risk[key] = reader.read(key, None, deadline)
                periods[name] = reader.pair(name, deadline)
            p = socket.snapshot("initial", riskInputs=risk)
            r = roll.start(p, periods, SETTINGS)
            ledger.write(event="initial", packet=p, periods=periods, result=public_result(r))
            assert roll.observation is not None, r
            socket.activate(p)
            # Diagnostic observation limit only; all original per-read,
            # initial 95s, handoff, heartbeat and decision limits still apply.
            end_observation = mono()+120000
            pending = prepared = None
            while mono() < end_observation:
                update = None
                if pending is not None and pending.done():
                    update, pending = pending.result(), None
                p = socket.snapshot("step", first=roll.next_frame, active=True,
                                    updates=[update] if update else [])
                at = wall()
                r = roll.step(p, at)
                ledger.write(event="step", packet=p, observed=at, result=public_result(r))
                assert roll.observation is not None and mono()-p["elapsed"] <= 2000
                if not quote_ok(roll, at):
                    assert not r["ready"]
                if pending is None and r.get("needs"):
                    pending = pool.submit(reader.refresh, r["needs"][0])
                if not r["ready"] or pending is not None or r.get("needs"):
                    prepared = None
                elif prepared is not None:
                    assert at-prepared[0] <= 8000
                    if roll.next_frame > prepared[1]:
                        final_at = wall()
                        result = roll.finalize_private(final_at)
                        ledger.write(event="finalize", observed=final_at, result=public_result(result))
                        assert "independent_candidate" in result
                        # Stop the real local socket. This is an explicit
                        # client-controlled shutdown, not claimed remote fault.
                        socket.stop.set()
                        socket.thread.join(timeout=3)
                        assert not socket.thread.is_alive() and not socket.error
                        ended, ended_wall = mono(), wall()
                        closed = close_and_probe(roll, p, ended_wall)
                        ledger.write(event="closed", elapsed=ended, observed=ended_wall,
                                     result=closed, controlled_local_shutdown=True)
                        return dict(session=sid, start=p["startElapsed"],
                                    ended=ended, ended_wall=ended_wall, publish=False)
                else:
                    prep_at = wall()
                    prep = roll.prepare_private(prep_at)
                    ledger.write(event="prepare", observed=prep_at, result=public_result(prep))
                    assert prep.get("prepared")
                    prepared = (prep_at, roll.next_frame)
                time.sleep(.5)
            raise Invalid("no complete independent decision in diagnostic bound")
    finally:
        roll.close()
        socket.stop.set()
        socket.thread.join(timeout=3)


def replay_session(folder, sid):
    """Independently compare every consumed decoded frame and raw REST response,
    then recompute admission and decisions using the unmodified worker."""
    wires = iter(lines(folder/"wire.jsonl"))
    reads = iter(lines(folder/"rest.jsonl"))
    roll = ContinuousObservation(dual=True)
    pr = packet = close = None
    final = False
    seq = 0
    quota = deque()
    last = None

    def frames(p):
        assert p["session"] == sid
        for frame in p["frames"]:
            w = next(wires)
            assert w["event"] == "frame"
            assert frame == dict(wall=w["wall"], elapsed=w["elapsed"], raw=decode(w["frame"]))

    def page(name, p, end):
        nonlocal seq, last
        r = next(reads)
        seq += 1
        assert (r["event"], r["sequence"], r["name"], r["end"], r["status"]) == ("read", seq, name, end, 200)
        assert sha256(r["body"].encode()).hexdigest() == r["sha256"]
        raw = json.loads(r["body"])
        assert raw["code"] == 0 and type(raw["code"]) is int
        assert raw == p["raw"] if end is None else raw["data"] == p["rows"]
        assert all(r[k] == p[k] for k in ("requested", "received", "requestedElapsed", "receivedElapsed"))
        assert r["requested"] >= pr["startWall"] and r["requestedElapsed"] >= pr["startElapsed"]
        w, e = r["requested"], r["requestedElapsed"]
        if last:
            assert w-last[0] >= 3500 and e-last[1] >= 3500
        while quota and w-quota[0][0] >= READ_BUDGET and e-quota[0][1] >= READ_BUDGET:
            quota.popleft()
        assert len(quota) < 19
        quota.append((w,e))
        last = (w,e)

    for row in lines(folder/"checkpoints.jsonl"):
        assert close is None
        kind = row["event"]
        if kind == "prefix":
            assert pr is None
            pr = row["packet"]
            assert pr["session"] == sid
            assert check_live_prefix(pr) == row["result"] and row["result"]["prefix_ok"]
        elif kind == "initial":
            p = row["packet"]
            assert pr is not None and packet is None
            assert all(pr[k] == p[k] for k in ("session","startWall","startElapsed","admissionMode"))
            assert p["frames"][:len(pr["frames"])] == pr["frames"]
            frames(p)
            for name in reversed(tuple(STEPS)):
                if name == "1m":
                    for key in ("contracts", "premiumIndex", "fundingRate"):
                        page(key,p["riskInputs"][key],None)
                for item in row["periods"][name]:
                    page(name,item,item["end"])
            assert seq == 19
            assert public_result(roll.start(p,row["periods"],SETTINGS)) == row["result"]
            assert roll.observation is not None
            packet = p
        elif kind == "step":
            p = row["packet"]
            frames(p)
            for u in p["updates"]:
                if u["kind"] == "period":
                    for item in u["pair"]:
                        page(u["name"],item,item["end"])
                else:
                    page(u["name"],u["value"],None)
            at = row["observed"]
            result = roll.step(p,at)
            assert roll.observation is not None and public_result(result) == row["result"]
            if not quote_ok(roll, at):
                assert not result["ready"]
            packet = p
        elif kind == "prepare":
            assert public_result(roll.prepare_private(row["observed"])) == row["result"]
        elif kind == "finalize":
            assert not final
            result = roll.finalize_private(row["observed"])
            assert public_result(result) == row["result"] and "independent_candidate" in result
            final = True
        elif kind == "closed":
            assert final and row["controlled_local_shutdown"] is True
            assert row["elapsed"] >= packet["elapsed"]
            assert close_and_probe(roll,packet,row["observed"]) == row["result"]
            close = row
        else:
            raise Invalid("unknown checkpoint")
    assert final and close
    for w in wires:
        assert w["event"] == "frame" and packet["elapsed"] <= w["elapsed"] <= close["elapsed"]
        decode(w["frame"])
    assert next(reads,None) is None
    return dict(session=sid,start=pr["startElapsed"],ended=close["elapsed"],
                ended_wall=close["observed"],publish=False)


def replay(folder):
    first, second = (replay_session(folder/str(sid),sid) for sid in (1,2))
    assert second["start"]-first["ended"] >= QUIET
    return dict(complete=True, sessions=2, quiet_ms=second["start"]-first["ended"],
                strict_120_minute_pass=False, publish=False, controlled_local_shutdown=True)


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 2:
        print(json.dumps(replay(Path(sys.argv[1]))))
    else:
        folder = Path(os.environ["RECOVERY_EVIDENCE"])
        folder.mkdir(parents=True, exist_ok=False)
        first = acquire(folder/"1",1)
        print(json.dumps(first),flush=True)
        # Exact original first-attempt quiet, no REST or WS during wait.
        while mono()-first["ended"] < QUIET:
            time.sleep(min(1,(QUIET-(mono()-first["ended"]))/1000))
        second = acquire(folder/"2",2)
        assert second["start"]-first["ended"] >= QUIET
        print(json.dumps(second),flush=True)
