"""Synthetic native checkpoint protocol and rolling evidence regressions."""
import copy
import json
import math
import sys

from app.archive import boundary
from app.market import STEPS, SYMBOL
import live_core as core
from continuous_observation import ContinuousObservation

# Existing synthetic profile; not a default or a real user's funds.
SETTINGS = {"capital": "20000", "risk": "1", "cap": "150", "min_rr": "1",
            "notional": "30000", "leverage": "2", "fee": "0.05", "slip": "0.02",
            "funding": "0.01", "max_rank": "98", "max_active": 2, "minutes": 15,
            "shares": [50, 30, 20],
            "enabled": ["趋势跟随", "趋势回调", "结构突破", "震荡区间", "假突破反转", "多周期共振"]}
BASE = 1766649602000
MONO = 100000
SESSION = 42


def point(offset):
    return BASE + offset, MONO + offset


def native_read(offset, **data):
    w, e = point(offset)
    return dict(requested=w, received=w+100, requestedElapsed=e,
                receivedElapsed=e+100, **data)


def bars(period, offset):
    w, _ = point(offset)
    end = boundary(period, w)
    return dict(end=end, rows=[dict(time=end-i*STEPS[period], open="50000",
                high="50010", low="49990", close="50001", volume="10")
                for i in range(200, 0, -1)])


def varying_bars(period, offset):
    # Explicit synthetic nonconstant history with enough indicator warmup.
    # Used only for same-boundary decision-protocol tests; not a signal
    # optimization, actual history, or a rolling overlap fixture.
    w, _ = point(offset)
    end = boundary(period, w)
    rows = []
    for i in range(300, 0, -1):
        t = end-i*STEPS[period]
        j = (t//STEPS[period]) % 10000
        c = 49500+2*(300-i)+int(55*math.sin((300-i)/9))
        o = c+(3 if i%2==0 else -5)
        rows.append(dict(time=t, open=str(o), high=str(max(c,o)+12),
                         low=str(min(c,o)-12), close=str(c), volume=str(20+j%13)))
    return dict(end=end, rows=rows)


def pair(period, offset, row_reader=bars):
    return [native_read(t, **row_reader(period, t)) for t in (offset, offset+3500)]


def raw_risk(name, offset):
    w, _ = point(offset)
    raw = {
        "contracts": [dict(symbol=SYMBOL, asset="BTC", currency="USDT", status=1,
                       pricePrecision=1, quantityPrecision=4, size="0.0001",
                       tradeMinQuantity="0.0001", tradeMinUSDT="2",
                       maintainTime=0, offTime=0)],
        "premiumIndex": dict(symbol=SYMBOL, markPrice="50001", indexPrice="50002",
                             lastFundingRate="0.0001", time=w, nextFundingTime=BASE+3600000),
        "fundingRate": [dict(symbol=SYMBOL, fundingTime=BASE-3600000, fundingRate="0.0001")],
    }
    return native_read(offset, raw={"code": 0, "data": raw[name]})


def frame(offset, raw):
    w, e = point(offset)
    return dict(wall=w, elapsed=e, raw=raw if isinstance(raw, str) else json.dumps(raw))


def updates(offset, *, trade=True, ping=True, volume="10"):
    at, _ = point(offset)
    result = [frame(offset, "Ping")] if ping else []
    if trade:
        result.append(frame(offset, dict(code=0, dataType=core.TOPIC, data=[
            dict(s=SYMBOL, p="50001", q="1", t=str(at), T=at)])))
    for period in STEPS:
        result.append(frame(offset, dict(code=0, dataType=SYMBOL+"@kline_"+period,
            s=SYMBOL, data=[dict(T=boundary(period, at), o="50000", h="50010",
                                l="49990", c="50001", v=volume)])))
    return result


def initial(row_reader=bars):
    frames = [frame(0, dict(code=0, id=t)) for t in core.TOPICS]
    frames.append(frame(0, "Ping"))
    for t in (1000, 20000, 40000, 60000, 72000):
        frames.extend(updates(t))
    offset = 5000
    pairs, risk = {}, {}
    for period in reversed(tuple(STEPS)):
        if period == "1m":
            for name in ("contracts", "premiumIndex", "fundingRate"):
                risk[name] = raw_risk(name, offset)
                offset += 3500
        pairs[period] = pair(period, offset, row_reader)
        offset += 7000
    w, e = point(73000)
    return dict(session=SESSION, startWall=BASE, startElapsed=MONO, wall=w,
                elapsed=e, frames=frames, riskInputs=risk), pairs


def checkpoint(session, offset, *, rest=None, frames=None, active=True):
    w, e = point(offset)
    return dict(session=SESSION, startWall=BASE, startElapsed=MONO,
                wall=w, elapsed=e, first=session.next_frame, active=active,
                frames=updates(offset) if frames is None else frames,
                updates=[] if rest is None else rest)


def check(check_strategy=False):
    results = []
    def record(label, value, expected):
        assert value["ready"] is expected and value["publish"] is False, (label, value)
        assert not set(value) & {"ticket", "side", "plan", "price", "quantity", "stop"}
        if value.get("independent_candidate") is not True:
            assert "rehearsal" not in value
        results.append(dict(case=label, ready=expected, reason=value["reason"]))
        return value

    # Reproduce actual Android contracts -> premiumIndex wall 3499ms,
    # elapsed 3500ms. The independent gate MUST continue to reject it.
    p, pairs = initial()
    premium = p["riskInputs"]["premiumIndex"]
    premium["requested"] -= 1
    premium["received"] -= 1
    rejected = ContinuousObservation()
    result = record("actual Android 3499ms wall / 3500ms elapsed rejected",
                    rejected.start(p, pairs, SETTINGS), False)
    assert result["reason"] == "initial REST pacing" and rejected.observation is None
    # An actual 1ms wait restores both original gap floors. Simulate
    # the native schedule, not retroactive evidence timestamp rewriting.
    p, pairs = initial()
    accepted = ContinuousObservation()
    record("both original 3500ms floors satisfied", accepted.start(p, pairs, SETTINGS), False)
    assert accepted.observation is not None

    # The exact first failing gate must survive the rolling inspection without
    # exposing market data, private profile, payload or any positive result.
    p, pairs = initial()
    pairs["1m"][1]["rows"][-1]["volume"]="11"
    rejected=ContinuousObservation()
    result=record("first closed pair mismatch is typed",rejected.start(p,pairs,SETTINGS),False)
    assert result["diagnostic"]=="PAIR_1m_MISMATCH" and rejected.observation is None
    p,pairs=initial()
    rejected=ContinuousObservation()
    result=record("explicit malformed profile remains typed denial",rejected.start(p,pairs,{"private":"not exported"}),False)
    assert result["diagnostic"]=="INSPECTION_PROFILE" and rejected.observation is None
    p,pairs=initial()
    p["riskInputs"]["premiumIndex"]["raw"]["data"]["nextFundingTime"]=p["wall"]
    rejected=ContinuousObservation()
    result=record("premium rollover remains typed denial",rejected.start(p,pairs,SETTINGS),False)
    assert result["diagnostic"]=="RISK_PREMIUM" and rejected.observation is None

    def make():
        s = ContinuousObservation()
        p, pairs = initial()
        record("initial frozen receipt is not current", s.start(p, pairs, SETTINGS), False)
        assert s.observation is not None
        return s

    def step(s, label, t, expected, **kw):
        p = checkpoint(s, t, **kw)
        return record(label, s.step(p, p["wall"]), expected)

    # Fresh-session protocol after confirmed same-1m regression.
    opening = boundary("1m", BASE) - 360000
    prior = opening + 12000
    for label, incidents, expected in [
        ("affected 1m independently closed in new session", [{"period": "1m", "open": opening, "priorReceipt": prior}], True),
        ("old affected 1m strictly outside complete working window",
         [{"period": "1m", "open": opening-300*60000, "priorReceipt": prior-300*60000}], True),
        ("two known incidents require both coordinates", [{"period": "1m", "open": opening, "priorReceipt": prior},
         {"period": "1m", "open": opening-60000, "priorReceipt": prior-60000}], True),
        ("duplicate incident", [{"period": "1m", "open": opening, "priorReceipt": prior}]*2, False),
        ("cooldown not elapsed", [{"period": "1m", "open": opening+120000, "priorReceipt": prior+120000}], False),
        ("future/unaligned affected open", [{"period": "1m", "open": opening+1, "priorReceipt": prior}], False),
        ("malformed incident with rejected market data", [{"period": "1m", "open": opening, "priorReceipt": prior, "volume": "9"}], False),
        ("empty explicit incident list", [], False),
    ]:
        s = ContinuousObservation()
        p, pages = initial()
        p["volumeRecovery"] = incidents
        out = record(label, s.start(p, pages, SETTINGS), False)
        assert (s.observation is not None) is expected
        if expected:
            proof = out["volume_recovery"]
            assert set(proof["confirmed"] + proof["outside"]) == {f'{v["period"]}:{v["open"]}' for v in incidents}
            assert all(int(v.split(":")[1]) < opening for v in proof["outside"])
        else:
            assert "volume_recovery" not in out
    s = ContinuousObservation()
    p, pages = initial()
    p["volumeRecovery"] = [{"period": "1m", "open": opening, "priorReceipt": prior}]
    for row in pages["1m"][1]["rows"]:
        if row["time"] == opening:
            row["volume"] = "11"
    out = record("affected closed candle disagreement is terminal", s.start(p, pages, SETTINGS), False)
    assert s.observation is None and "volume_recovery" not in out
    from continuous_observation import verify_volume_recovery
    s = ContinuousObservation()
    p, pages = initial()
    assert s.start(p, pages, SETTINGS)["publish"] is False
    records = copy.deepcopy(s.observation.records)
    records["1m"] = [r for r in records["1m"] if json.loads(r[1])["time"] != opening]
    try:
        verify_volume_recovery([{"period": "1m", "open": opening, "priorReceipt": prior}], BASE, records)
        raise AssertionError("missing affected coordinate")
    except ValueError:
        results.append(dict(case="missing affected coordinate in working history rejected", ready=False, reason="volume recovery"))
    # Exact coordinates for all eight periods, including coincident openings.
    s = ContinuousObservation()
    p, pages = initial()
    incidents = []
    for period, step_ms in STEPS.items():
        op = boundary(period, BASE) - 6 * step_ms
        incidents.append({"period": period, "open": op, "priorReceipt": op + 1000})
    p["volumeRecovery"] = incidents
    proof = record("all eight affected periods independently confirmed", s.start(p, pages, SETTINGS), False)["volume_recovery"]
    assert set(proof["confirmed"]) == {f'{row["period"]}:{row["open"]}' for row in incidents}
    assert not proof["outside"]
    # Same opening in 1m and 30m must not alias, even after cooldown.
    op = boundary("30m", BASE) - STEPS["30m"]
    both = [{"period": q, "open": op, "priorReceipt": op + 1000} for q in ("1m", "30m")]
    proof = verify_volume_recovery(both, BASE, s.observation.records)
    assert set(proof["confirmed"]) == {f"1m:{op}", f"30m:{op}"}
    for incident, at, label in [
        ({"period": "30m", "open": op, "priorReceipt": op + 1000}, op + 600000, "30m still forming after quiet time"),
        ({"period": "1w", "open": boundary("1w", BASE), "priorReceipt": boundary("1w", BASE)+1000},
         boundary("1w", BASE)+300001, "weekly still forming after quiet time"),
        ({"period": "2m", "open": op, "priorReceipt": op + 1000}, BASE, "non-contract period"),
    ]:
        try:
            verify_volume_recovery([incident], at, s.observation.records)
            raise AssertionError(label)
        except ValueError:
            results.append(dict(case=label, ready=False, reason="volume recovery"))
    missing = copy.deepcopy(s.observation.records)
    missing["30m"] = [r for r in missing["30m"] if json.loads(r[1])["time"] != op]
    try:
        verify_volume_recovery(both, BASE, missing)
        raise AssertionError("1m evidence cannot replace missing 30m row")
    except ValueError:
        results.append(dict(case="missing 30m despite 1m coordinate rejected", ready=False, reason="volume recovery"))
    s = make()
    step(s, "same session after first receipt", 90000, True)
    step(s, "continuous beyond original bounded capture", 110000, True)
    v = step(s, "1m boundary blocks old confirmed history", 120000, False)
    assert v["needs"] == ["period:1m"]
    v = step(s, "independent 1m double read restores", 127000, True,
             rest=[dict(kind="period", name="1m", pair=pair("1m", 122000))])
    assert v["needs"] == []
    if check_strategy:
        v = s.shadow(BASE+127000)
        record("original strategy shadow remains non-executable", v, False)
        assert v["evaluated_families"] == 6, v
    for t in (147000, 167000):
        v = step(s, "ongoing heartbeat and fresh trade "+str(t), t, True)
        assert v["needs"] == ([] if t == 147000 else ["risk:premiumIndex"])
    v = step(s, "next minute awaits current pair", 180000, False)
    assert v["needs"] == ["risk:premiumIndex", "period:1m"]
    step(s, "new closed minute independently updated", 187000, True,
         rest=[dict(kind="period", name="1m", pair=pair("1m", 182000))])
    step(s, "fresh market but expired premium input", 208000, False)
    v = step(s, "fresh independently requested premium restores", 213000, True,
             rest=[dict(kind="risk", name="premiumIndex", value=raw_risk("premiumIndex", 211000))])
    assert v["needs"] == []
    assert s.refresh_needs(BASE+300000) == ["period:5m", "period:1m"]

    # The three actual 5m boundaries justified a conservative floor only,
    # not trusting later values. Test the floor directly and through the
    # original full rolling replay with synthetic inputs.
    from closed_settlement_policy import verify_pair_settlement, settlement_wait
    for period in ("5m", "15m", "30m", "1h"):
        for phase in (0, 9000, 12500, 21999, 22000, 36000):
            w = boundary(period, BASE) + phase
            assert settlement_wait(period, w) == max(0, 22000-phase)
            sample=pair(period,w-BASE)
            try:
                verify_pair_settlement(period,sample)
            except ValueError:
                assert phase<22000
            else:
                assert phase>=22000
    for period in ("1m", "4h", "1d", "1w"):
        assert settlement_wait(period,boundary(period,BASE))==0
    for at, changed, accepted, label in (
        (307000, False, False, "actual-phase equivalent early 5m pair is refused"),
        (319999, False, False, "5m first read one millisecond before floor"),
        (320000, False, True, "5m pair at settlement floor accepted only as closed input"),
        (320000, True, False, "5m later pair still rejects changed closed data"),
    ):
        s=make()
        for t in range(90000,300000,20000):
            p=checkpoint(s,t)
            s.step(p,p["wall"])
            assert s.observation is not None
        p=checkpoint(s,300000)
        s.step(p,p["wall"])
        assert s.observation is not None
        if at>315000:
            p=checkpoint(s,315000)
            s.step(p,p["wall"])
        samples=pair("5m",at)
        if changed:
            samples[1]["rows"][-1]["volume"]="11"
        p=checkpoint(s,at+4000,rest=[dict(kind="period",name="5m",pair=samples)])
        v=record(label,s.step(p,p["wall"]),False)
        assert (s.observation is not None)==accepted, v
        if accepted:
            assert s.observation.latest["5m"]==boundary("5m",BASE+at)
            assert "period:1m" in v["needs"], "other inputs remain required"

    # Wrong sequence, identity, clock, stale worker receipt and explicit close.
    for label, mutate, delay in [
        ("omitted sequence", lambda p: p.update(first=p["first"]+1), 0),
        ("replayed sequence", lambda p: p.update(first=p["first"]-1), 0),
        ("new socket same timestamps", lambda p: p.update(session=SESSION+1), 0),
        ("same id previous clock origin", lambda p: p.update(startElapsed=MONO-1), 0),
        ("clock shift", lambda p: p.update(elapsed=p["elapsed"]+501), 0),
        ("expired worker handoff", lambda p: None, 2001),
        ("explicit disconnected transport", lambda p: p.update(active=False), 0),
    ]:
        s = make()
        p = checkpoint(s, 90000)
        mutate(p)
        record(label, s.step(p, p["wall"]+delay), False)
        assert s.observation is None
        step(s, "closed session cannot resurrect "+label, 91000, False)

    s = make()
    step(s, "future forming raw frame", 90000, False,
         frames=[frame(90000, dict(code=0, dataType=SYMBOL+"@kline_1m", s=SYMBOL,
            data=[dict(T=boundary("1m", BASE+90000)+60000, o="50000", h="50010",
                       l="49990", c="50001", v="10")]))])
    assert s.observation is None
    s = make()
    step(s, "cumulative forming volume regression", 90000, False,
         frames=updates(90000, volume="9"))
    assert s.observation is None

    s = make()
    step(s, "only old trade cannot remain fresh", 90000, False,
         frames=updates(90000, trade=False))
    step(s, "new trade restores within same session", 91000, True)
    s = make()
    step(s, "empty frame batch is not manufactured fresh", 90000, False, frames=[])
    step(s, "heartbeat expiration invalidates even without new messages", 100000, False,
         frames=[])
    assert s.observation is None

    for label, mutate in [
        ("old minute pair", lambda p: p.update(updates=[dict(kind="period", name="1m",
                                                             pair=pair("1m", 65000))])),
        ("REST monotonic mismatch", lambda p: p["updates"][0]["pair"][1].update(
            receivedElapsed=p["updates"][0]["pair"][1]["receivedElapsed"]+501)),
        ("REST spacing violation", lambda p: p["updates"][0].update(pair=[
            native_read(122000, **bars("1m", 122000)), native_read(123000, **bars("1m", 123000))])),
        ("independent history revision", lambda p: [
            page["rows"][-2].update(volume="11") for page in p["updates"][0]["pair"]]),
    ]:
        s = make()
        step(s, "prepare boundary "+label, 95000, True)
        step(s, "boundary block "+label, 119000, False)
        p = checkpoint(s, 127000, rest=[dict(kind="period", name="1m", pair=pair("1m", 122000))])
        mutate(p)
        record(label, s.step(p, p["wall"]), False)
        assert s.observation is None

    s = ContinuousObservation()
    p, pairs = initial()
    p["wall"] += 95000
    p["elapsed"] += 95000
    record("initial acquisition over original 95s budget", s.start(p, pairs, SETTINGS), False)
    assert s.observation is None
    p, pairs = initial()
    p["riskInputs"]["contracts"].pop("requestedElapsed")
    record("missing initial raw dual clock", s.start(p, pairs, SETTINGS), False)
    assert s.observation is None
    p, pairs = initial()
    record("no implicit risk profile", s.start(p, pairs, None), False)
    assert s.observation is None
    if check_strategy:
        def private_start():
            p, pairs = initial(varying_bars)
            s = ContinuousObservation()
            record("nonconstant initial still not current", s.start(p, pairs, SETTINGS), False)
            assert s.observation is not None
            v = record("frozen initial cannot run shadow", s.shadow(p["wall"]), False)
            assert "evaluated_families" not in v
            v = record("frozen initial cannot prepare", s.prepare_private(p["wall"]), False)
            assert not v["prepared"]
            step(s, "current checkpoint with warmed indicators", 90000, True)
            v = record("original analysis prepares privately", s.prepare_private(BASE+90000), False)
            assert v["prepared"] is True
            return s

        s = private_start()
        v = record("no second checkpoint blocks and consumes", s.finalize_private(BASE+90000), False)
        assert "independent_candidate" not in v
        step(s, "a later checkpoint cannot resurrect consumed plan", 91000, True)
        v = record("finalize is one use", s.finalize_private(BASE+91000), False)
        assert "independent_candidate" not in v

        s = private_start()
        step(s, "new observed frames for second decision", 91000, True)
        v = record("original second decision no candidate", s.finalize_private(BASE+91000), False)
        assert v["independent_candidate"] is False and "无合格候选或风控拒绝" in v["reason"]
        v = record("second success receipt cannot replay", s.finalize_private(BASE+91000), False)
        assert "independent_candidate" not in v

        # Explicit protocol fixture, NOT an original strategy signal or a
        # public market result. Original engine positive paths are separately
        # tested by the two-phase fixture suite.
        import two_phase_eval
        s = private_start()
        step(s, "synthetic transport fixture for positive rollback handoff", 91000, True)
        synthetic = dict(state="候选通过二次独立校验", publish=False,
                         ticket={"fixture": "synthetic"}, limits={"max_active": 2},
                         quote={"symbol": SYMBOL}, at=BASE+91000)
        prior_decision = two_phase_eval.decision_on_fresh_observation
        try:
            two_phase_eval.decision_on_fresh_observation = lambda *_: synthetic
            v = record("bounded positive private rollback envelope", s.finalize_private(BASE+91000), False)
        finally:
            two_phase_eval.decision_on_fresh_observation = prior_decision
        assert v["independent_candidate"] is True and v["rehearsal"] == {
            k: synthetic[k] for k in ("ticket", "limits", "quote", "at")}
        assert "rehearsal" not in s.finalize_private(BASE+91000)

        s = private_start()
        step(s, "empty checkpoint still within original quote age", 91000, True, frames=[])
        v = record("second needs actual new frame evidence", s.finalize_private(BASE+91000), False)
        assert "independent_candidate" not in v

        s = private_start()
        step(s, "risk refresh same session", 91000, True,
             rest=[dict(kind="risk", name="premiumIndex", value=raw_risk("premiumIndex", 90500))])
        v = record("fresh REST evidence invalidates prior prepare", s.finalize_private(BASE+91000), False)
        assert "independent_candidate" not in v

        s = private_start()
        step(s, "second checkpoint after originally bounded decision", 99000, True)
        v = record("second decision deadline cannot be extended", s.finalize_private(BASE+99000), False)
        assert "independent_candidate" not in v

        s = private_start()
        step(s, "later checkpoint current", 91000, True)
        v = record("second worker handoff stale", s.finalize_private(BASE+93001), False)
        assert "independent_candidate" not in v

        s = private_start()
        step(s, "last minute before boundary", 115000, True)
        v = record("reprepare only from current evidence", s.prepare_private(BASE+115000), False)
        assert v["prepared"]
        step(s, "rollover makes old history noncurrent", 120000, False)
        v = record("rollover invalidates prepared decision", s.finalize_private(BASE+120000), False)
        assert "independent_candidate" not in v

        s = private_start()
        step(s, "wrong generation invalidates prepared", 91000, False, active=False)
        v = record("closed session cannot finalize", s.finalize_private(BASE+91000), False)
        assert "independent_candidate" not in v

    print(json.dumps(dict(synthetic_only=True, cases=len(results), passed=len(results),
                          results=results), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    check("--strategy" in sys.argv)
