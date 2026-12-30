"""Two-recording original strategy validation, private rehearsal only.

The native transport must independently stay live and match the session/revision
before dry-run journal use. These functions never publish or modify a journal.
"""
from copy import deepcopy
from types import SimpleNamespace

import app.analysis.service as svc
import live_core as core
from app.strategy.config import DEFAULT, Profile
from app.strategy.engine import choose, market_check
from app.strategy.signals import admit, detect
from app.strategy.validation import publication
from live_replay import check_live_recording
from risk_inputs import RiskInputs


def withheld(state):
    return {"state":state,"publish":False}


def validated_risk(o,sid,raw,profile,clock):
    r=RiskInputs()
    r.configure(profile)
    if r.profile is None:
        raise ValueError("risk inputs")
    end=clock[0]
    # Replay validated metadata at its actual receipt, rather than pretending
    # it arrived after engine computation. The final view still applies the
    # original per-field TTL and stale/future guards at the final cutoff.
    try:
        for name,value in raw.items():
            clock[0]=value["received"]
            if not r.accept(o,sid,name,value["requested"],value["received"],value["raw"]):
                raise ValueError("risk inputs")
    finally:
        clock[0]=end
    current=r.view(o,sid)
    if not current["ready"]:
        raise ValueError("risk inputs")
    return current


def original_analysis(o,sid):
    captured=o.capture(sid)
    if not captured["ready"]:
        raise ValueError("capture")
    prior,db=svc.capture,o.db
    try:
        svc.capture=lambda *_:(captured["at"],captured["at"],deepcopy(captured["records"]))
        o.db=SimpleNamespace(engine=None,disputed_intervals=db.disputed_intervals,read=lambda *_:[])
        return svc.Engine().run(o,plot=True),captured
    finally:
        svc.capture=prior
        o.db=db


def decision_on_fresh_observation(a,signals,final,risk,at):
    """Original functions, no bypass or default profile. Private return only."""
    if admit(a,at,DEFAULT):
        return withheld("行情或结构变化")
    profile=Profile.model_validate(risk["profile"])
    try:
        market_check(a,final["quote"],risk["contract"],at,DEFAULT)
        ticket,reasons=choose(a,signals,final["quote"],risk["contract"],at,profile,DEFAULT,risk["funding"])
        if ticket is None:
            return withheld("无合格候选或风控拒绝")
        publication(ticket,signals,a,profile,DEFAULT,at,final["quote"],risk["contract"],funding=risk["funding"])
        # Output is for the local transaction rehearsal ONLY; never render
        # these fields to users or send them over a network.
        return {"state":"候选通过二次独立校验","publish":False,"ticket":ticket,
                "limits":{"budget":str(profile.budget),"notional":str(min(profile.notional,profile.capital*profile.leverage)),
                          "max_active":profile.max_active},
                "quote":deepcopy(final["quote"]["data"]),"at":at}
    except ValueError:
        return withheld("独立风控验证未通过")


class TwoPhase:
    def __init__(self):
        self.prepared=None

    def prepare(self,packet,periods,profile):
        self.prepared=None
        def inspect(o,sid,raw,clock):
            try:
                risk=validated_risk(o,sid,raw,profile,clock)
                analysis,captured=original_analysis(o,sid)
                if admit(analysis,captured["at"],DEFAULT,quality_only=True):
                    return withheld("已确认行情分析无效")
                self.prepared={"identity":tuple(packet[k] for k in ("session","startWall","startElapsed")),
                               "wall":packet["wall"],"elapsed":packet["elapsed"],
                               "frames":deepcopy(packet["frames"]),"records":deepcopy(captured["records"]),
                               "risk":deepcopy(risk),"raw":deepcopy(raw),"periods":deepcopy(periods),
                               "profile":deepcopy(profile),"analysis":analysis,"signals":detect(analysis,DEFAULT)}
                return withheld("等待第二次实时核验")
            except (ValueError,TypeError,KeyError,ArithmeticError):
                return withheld("参考方案或计算条件无效")
        result=check_live_recording(packet,periods,inspection=inspect)
        return result.get("inspection",withheld("行情准入未通过"))

    def finalize(self,packet,periods):
        prior=self.prepared
        self.prepared=None
        if prior is None:
            return withheld("未取得首次核验")
        try:
            if (tuple(packet[k] for k in ("session","startWall","startElapsed"))!=prior["identity"]
                or packet["wall"]<prior["wall"] or packet["elapsed"]<=prior["elapsed"]
                or len(packet["frames"])<len(prior["frames"])
                or packet["frames"][:len(prior["frames"])]!=prior["frames"]
                or packet["riskInputs"]!=prior["raw"] or periods!=prior["periods"]):
                return withheld("会话、历史或风险证据变化")
        except (ValueError,TypeError,KeyError):
            return withheld("证据结构异常")
        def inspect(o,sid,raw,clock):
            try:
                final=o.capture(sid)
                risk=validated_risk(o,sid,raw,prior["profile"],clock)
                if not final["ready"] or final["records"]!=prior["records"] or risk!=prior["risk"]:
                    return withheld("会话、历史或风险证据变化")
                return decision_on_fresh_observation(prior["analysis"],prior["signals"],final,risk,core.now())
            except (ValueError,TypeError,KeyError,ArithmeticError):
                return withheld("二次风险复核无效")
        result=check_live_recording(packet,periods,inspection=inspect)
        return result.get("inspection",withheld("第二次行情准入未通过"))


def analysis_snapshot(prior, receipt, at):
    """Bounded, read-only explanation of an already completed second decision.

    Does not calculate or modify a strategy/order. Never contains prices,
    quantities, profile, ticket, or private rollback evidence. The original
    worker result and admission policy are untouched.
    """
    from app.market import STEPS
    from app.strategy.config import NAMES
    if (type(receipt.get("independent_candidate")) is not bool or
            receipt.get("publish") is not False or prior is None):
        return None
    a = prior["analysis"]
    if admit(a, at, DEFAULT, quality_only=True) or not 0 <= at-a["as_of"] <= 8000:
        return None
    gate = admit(a, at, DEFAULT)
    reasons = {"private second decision: 候选通过二次独立校验": "候选通过独立校验，尚未发布",
               "private second decision: 行情或结构变化": "行情或结构变化",
               "private second decision: 无合格候选或风控拒绝": "无合格候选或风控拒绝",
               "private second decision: 独立风控验证未通过": "独立风控验证未通过"}
    reason = gate or reasons.get(receipt["reason"])
    if not reason or len(reason)>64:
        return None
    found = {s["name"] for s in prior["signals"]}
    directions = [a["frames"][k]["trend"]["direction"] for k in STEPS]
    if any(type(d) is not int or d not in [-1,0,1] for d in directions):
        return None
    return {"at":at,"as_of":a["as_of"],"reason":reason,
            "periods":directions,
            "families":[0 if gate else 1 if name in found else 2 for name in NAMES]}
