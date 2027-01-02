"""Private experimental shadow evaluation on captured inputs. Never publishes.

This is deliberately not a device service: an isolated runtime has one caller,
no concurrent Engine/capture users, no native transport, no database publisher.
"""
from types import SimpleNamespace
from copy import deepcopy

import live_core as core
import app.analysis.service as svc
from app.strategy.config import DEFAULT, Profile, NAMES
from app.strategy.engine import market_check, choose
from app.strategy.signals import admit, detect
from app.strategy.validation import publication


def evaluate(observation, inputs, session):
    initial=observation.capture(session)
    risk=inputs.view(observation,session)

    def withheld(reason, **extra):
        return dict(publish=False,decision="观望或未开放",reason=reason,**extra)

    if not initial["ready"] or not risk["ready"]:
        return withheld(initial.get("reason") or risk.get("reason"))
    at=initial["at"]
    # Run Engine's real live branch with the captured same-session records.
    # No rewriting/promotion of historical Engine output.
    prior=svc.capture
    original_db=observation.db
    try:
        svc.capture=lambda *_: (at, at, deepcopy(initial["records"]))
        observation.db=SimpleNamespace(engine=None,disputed_intervals=original_db.disputed_intervals,
                                       read=lambda *_: [])
        analysis=svc.Engine().run(observation,plot=True)
    finally:
        svc.capture=prior
        observation.db=original_db
    # Recheck the session, every captured bar, quote, risk and settings. No
    # stale decision is allowed to survive calculation or config changes.
    final=observation.capture(session)
    current_risk=inputs.view(observation,session)
    if (not final["ready"] or not current_risk["ready"] or
        final["records"]!=initial["records"] or final["quote"]["data"]!=initial["quote"]["data"]
        or current_risk!=risk):
        return withheld("计算期间行情或风险参数变化")
    stamp=core.now()
    decision_gate=admit(analysis,stamp,DEFAULT)
    summary=dict(mode=analysis["mode"],freshness=analysis["freshness"],
                 periods=len(analysis["frames"]),family_count=len(NAMES),
                 analysis_validity=analysis["analysis_validity"],
                 missing=analysis["missing"],
                 unavailable=analysis["participation"]["unavailable"])
    if decision_gate:
        return withheld(decision_gate,**summary)
    profile=Profile.model_validate(risk["profile"])
    try:
        market_check(analysis,final["quote"],risk["contract"],stamp,DEFAULT)
        signals=detect(analysis,DEFAULT)
        ticket,reasons=choose(analysis,signals,final["quote"],risk["contract"],stamp,profile,DEFAULT,risk["funding"])
        if ticket is None:
            return withheld("；".join(reasons),candidate_count=len(signals),**summary)
        publication(ticket,signals,analysis,profile,DEFAULT,stamp,final["quote"],risk["contract"],funding=risk["funding"])
        last=observation.capture(session)
        last_risk=inputs.view(observation,session)
        if (not last["ready"] or last["records"]!=final["records"]
            or last["quote"]["data"]!=final["quote"]["data"] or last_risk!=risk):
            return withheld("核验后行情变化",**summary)
        # The original repository's aggregate budget, active-plan uniqueness,
        # persistent lifecycle and true device transport have not run. Never
        # expose side, prices, risk quantity, or a valid-looking strategy card.
        return withheld("候选通过独立校验；持久化发布门仍未开放",candidate_count=len(signals),**summary)
    except ValueError as exc:
        return withheld(str(exc),**summary)
