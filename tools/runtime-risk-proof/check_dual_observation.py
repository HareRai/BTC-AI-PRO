"""Synthetic regression of the separate dual protocol; never online evidence."""
from copy import deepcopy
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import live_core as core
from app.market import STEPS, SYMBOL
from check_continuous_observation import SETTINGS, initial, checkpoint, updates, frame, pair
from continuous_observation import ContinuousObservation
from dual_observation import MODE
from live_replay import check_live_prefix, check_live_recording


def closed_bars(period, offset):
    from check_continuous_observation import bars
    rows = bars(period, offset)
    for row in rows["rows"]:
        row.update(open="50000", close="50000", volume=str(STEPS[period]//60000))
    return rows


def trade_only(frames):
    return [f for f in frames if f["raw"] == "Ping"
            or core.TOPIC in f["raw"]]


def packet():
    p, rows = initial(closed_bars)
    p["admissionMode"] = MODE
    p["frames"] = trade_only(p["frames"])
    # Actual BingX acknowledgement recorded in the first live-run failure.
    p["frames"][0]["raw"] = json.dumps(dict(id=core.TOPIC,code=0,msg="",dataType="",data=None))
    return p, rows


def make():
    s = ContinuousObservation(dual=True)
    p, rows = packet()
    result = s.start(p, rows, SETTINGS)
    assert result["publish"] is False and result["ready"] is False, result
    assert s.observation is not None, result
    return s


def step(s, at, frames=None, rest=None, mode=MODE):
    p = checkpoint(s, at, frames=trade_only(updates(at)) if frames is None else frames, rest=rest)
    p["admissionMode"] = mode
    r = s.step(p, p["wall"])
    assert r["publish"] is False and "rehearsal" not in r
    if s.observation is not None:
        with s._clock(p["wall"]):
            full=s.observation.capture(s.observation.generation)
            gate=s.observation.capture_gate(s.observation.generation)
            assert gate=={k:v for k,v in full.items() if k not in ("records","quote")}
            assert not {"records","quote"} & gate.keys()
    return r


def check_rollover_priority():
    # Synthetic acquisition-order contract at the actual failed UTC
    # six-period boundary; no generated quote/market readiness.
    from datetime import datetime, timezone
    from app.archive import boundary
    at = int(datetime(2026, 12, 30, 12, tzinfo=timezone.utc).timestamp() * 1000)
    latest = {k: boundary(k, at - 1) for k in STEPS}
    for dual in (False, True):
        s = ContinuousObservation(dual=dual)
        s.observation = SimpleNamespace(latest=dict(latest), generation=1)
        s.risk = SimpleNamespace(observed={})
        due = s.refresh_needs(at)
        assert set(due) == {"period:" + k for k in ("1m", "5m", "15m", "30m", "1h", "4h")} | {
            "risk:contracts", "risk:premiumIndex", "risk:fundingRate"}
        if dual:
            assert due[:6] == ["period:" + k for k in ("1m", "4h", "1h", "30m", "15m", "5m")]
            assert due[6:] == ["risk:contracts", "risk:premiumIndex", "risk:fundingRate"]
        else:
            assert due[0] == "period:4h" and due[-1] == "period:1m"
        # Already verified minute is not re-read just for priority.
        s.observation.latest["1m"] = boundary("1m", at)
        assert "period:1m" not in s.refresh_needs(at)
    print("PASS dual six-period rollover priority; original gate order retained")


def check_coincident_close(target, expected):
    """Simulate the exact serial request order (not actual BingX evidence).
    Preserve original 3.5 s pace, measured 22s floors, 24s minute reserve,
    complete two-page overlap, and current checkpoint/heartbeat gates.
    """
    import check_continuous_observation as fixtures
    from closed_settlement_policy import settlement_wait
    from app.archive import boundary
    old = fixtures.BASE
    t=int(target.timestamp()*1000)
    fixtures.BASE=t-90000
    try:
        s=make()
        assert step(s,85000)["ready"]
        r=step(s,90000)
        assert not r["ready"] and r["needs"]==["period:"+p for p in expected],r
        prior=85000
        # The 1m close is read at +2/+5.5s; no high period may consume its
        # original safe window. Other periods retain their settlement floor.
        request=90002
        for index, period in enumerate(expected):
            request=max(request,92000)
            request+=settlement_wait(period,fixtures.BASE+request)
            if period=="1m":
                assert 2000<=request-90000<36000
            cutoff=request+3600
            # Keep real-like rolling checkpoints while REST is pending.
            for at in range(prior+1000,cutoff,1000):
                if at<=90000:
                    continue
                v=step(s,at)
                assert not v["ready"],(period,v)
            update=dict(kind="period",name=period,pair=pair(period,request,closed_bars))
            r=step(s,cutoff,rest=[update])
            assert r["ready"] is (index==len(expected)-1),(period,r)
            assert r["needs"]==["period:"+p for p in expected[index+1:]],(period,r)
            prior=cutoff
            request+=7000
        assert prior<150000
        assert s.observation.latest["1m"]==boundary("1m",t)
    finally:
        fixtures.BASE=old


def run():
    check_rollover_priority()
    # Synthetic version of the observed +205..259ms trade-clock lead.
    # The original future gate must reject, then only actual (not adjusted)
    # later wall time may meet the exact same original readiness rule.
    s=make()
    frames=trade_only(updates(90000))
    raw=json.loads(frames[-1]["raw"])
    raw["data"][0]["T"]+=250
    frames[-1]["raw"]=json.dumps(raw)
    v=step(s,90000,frames=frames)
    assert not v["ready"] and v["diagnostic"]=="MARKET_QUOTE_FUTURE",v
    v=step(s,90249,frames=[])
    assert not v["ready"] and v["diagnostic"]=="MARKET_QUOTE_FUTURE",v
    v=step(s,90250,frames=[])
    assert v["ready"] and v["diagnostic"]=="READY",v
    with s._clock(s.wall):
        captured=s.observation.capture(s.observation.generation)
        saved=deepcopy(s.observation.records)
        captured["records"].clear()
        assert s.observation.records==saved
        assert s.observation.capture_gate(s.observation.generation)["ready"]
    print("PASS exact gate-only/full-capture equivalence; future remains blocked until actual wall catches up; full history detached")
    p, rows = packet()
    assert check_live_prefix(p)["prefix_ok"]
    wrong=deepcopy(p)
    wrong["frames"][0]["raw"]=json.dumps(dict(id=core.TOPIC,code=0,dataType=SYMBOL+"@kline_1m",data=None))
    assert not check_live_prefix(wrong)["prefix_ok"]
    assert not check_live_recording(p, rows)["ready"]
    assert check_live_recording(p, rows, dual=True)["ready"]
    assert not ContinuousObservation().start(p, rows, SETTINGS)["ready"]
    s = make()
    assert step(s, 74000)["ready"]
    assert len(s.observation.acks) == 1 and not s.observation.forming
    print("PASS explicit mode, independent eight-period windows, one trade topic")
    # Equal-time disagreement must invalidate quote immediately; equal-time
    # repeat may not repair it. A strictly newer actual trade is required.
    stamp = p["startWall"]+74000
    bad = frame(74100, dict(code=0, dataType=core.TOPIC, data=[
        dict(s=SYMBOL,p="50002",q="1",t="777",T=stamp)]))
    assert not step(s, 74100, [bad])["ready"]
    same = frame(74200, dict(code=0, dataType=core.TOPIC, data=[
        dict(s=SYMBOL,p="50001",q="1",t="778",T=stamp)]))
    assert not step(s, 74200, [same])["ready"]
    assert step(s, 74300)["ready"]
    future = frame(74400,dict(code=0,dataType=core.TOPIC,data=[
        dict(s=SYMBOL,p="50001",q="1",t="779",T=p["startWall"]+75000)]))
    assert not step(s,74400,[future])["ready"]
    assert step(s,75100)["ready"]
    assert not step(s,86000, [frame(86000,"Ping")])["ready"]
    print("PASS ambiguous, equal-time repeat, future and stale quote blocked")
    s=make()
    forming = [f for f in updates(74000) if "@kline_" in f["raw"]]
    assert not step(s,74000,forming)["ready"] and s.observation is None
    s=make()
    assert not step(s,74000,mode="legacy")["ready"] and s.observation is None
    s=make()
    assert not step(s,74000,[frame(74000,dict(code=0,id=SYMBOL+"@kline_1m"))])["ready"]
    assert s.observation is None
    p,rows=packet()
    p["volumeRecovery"]=[]
    s=ContinuousObservation(dual=True)
    assert not s.start(p,rows,SETTINGS)["ready"] and s.observation is None
    print("PASS unsolicited frame, ack, mode switch and legacy fence proof rejected")
    p,rows=packet()
    for page in rows["5m"]:
        page["rows"][-1]["volume"]="6"
    assert not check_live_recording(p,rows,dual=True)["ready"]
    rejected=ContinuousObservation(dual=True)
    result=rejected.start(p,rows,SETTINGS)
    assert result["diagnostic"]=="MARKET_COHERENCE" and rejected.observation is None
    p,rows=packet()
    rows["1m"][1]["rows"][-1]["volume"]="2"
    assert not check_live_recording(p,rows,dual=True)["ready"]
    rejected=ContinuousObservation(dual=True)
    result=rejected.start(p,rows,SETTINGS)
    assert result["diagnostic"]=="PAIR_1m_MISMATCH" and rejected.observation is None
    print("PASS exact cross-period disagreement and independent pair mismatch blocked")
    s=make()
    # At next minute, quote cannot make previous windows current.
    for t in (90000,110000,118000):
        step(s,t)
    assert not step(s,119000)["ready"]
    assert step(s,124000,rest=[dict(kind="period",name="1m",pair=pair("1m",119000,closed_bars))])["ready"]
    print("PASS new closed boundary withheld until independently refreshed")
    s=make()
    for t in (90000,110000,118000):
        step(s,t)
    revised=pair("1m",119000,closed_bars)
    for page in revised:
        page["rows"][-2]["volume"]="2"
    assert not step(s,124000,rest=[dict(kind="period",name="1m",pair=revised)])["ready"]
    assert s.observation is None
    print("PASS previous verified close revision destroys session")
    check_coincident_close(datetime(2026,12,30,12,tzinfo=timezone.utc),
                           ["1m","4h","1h","30m","15m","5m"])
    check_coincident_close(datetime(2027,1,4,0,tzinfo=timezone.utc),
                           ["1m","1w","1d","4h","1h","30m","15m","5m"])
    print("PASS simultaneous 4h and weekly close: 1m first, 8-window gate still blocks until all verified")
    print("dual admission synthetic regression PASS (not online or device acceptance)")


if __name__=="__main__":
    run()
