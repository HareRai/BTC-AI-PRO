"""Experimental same-session validation of public risk inputs; no ticket or order."""
from copy import deepcopy

import live_core as core
import public_fields as public
from app.market import Invalid, timestamp
from app.strategy.config import contract, Profile

# Same original collector lifetimes. No extrapolation of funding.
FIELDS = {"contracts": 3600000, "premiumIndex": core.TTL["premiumIndex"],
          "fundingRate": core.TTL["fundingRate"]}


class RiskInputs:
    def __init__(self):
        self.observed={}
        self.profile=None

    def configure(self, data):
        # No default scenario, no actual account. Explicit user inputs only.
        self.profile=None
        if data is not None:
            self.profile=Profile.model_validate(data)

    def accept(self, observation, session, name, requested, received, raw):
        if name not in FIELDS:
            return False
        self.observed.pop(name,None)  # a failed update never leaves an older usable value
        at=core.now()
        try:
            if (session!=observation.generation or observation.ws is None
                or observation.state!="connected"
                or type(requested) is not int or type(received) is not int
                or not observation.started<=requested<=received<=at
                or received-requested>12000 or at-received>12000
                or not isinstance(raw,dict) or type(raw.get("code")) is not int
                or raw["code"]!=0):
                raise Invalid("session/request")
            data=raw["data"]
            if name=="contracts":
                # The official endpoint returns a list; use the original
                # selector and only inspect the exact BTC-USDT row.
                result=contract(data,received)
                row=next(x for x in data if x["symbol"]=="BTC-USDT")
                public.check_fields(name,row)
                stamp=received
            elif name=="premiumIndex":
                row=public.check_fields(name,data)
                stamp=timestamp(row["time"],at) if row.get("time") is not None else received
                if row["nextFundingTime"]<=at or type(row["nextFundingTime"]) is not int:
                    raise Invalid("settlement")
                result=deepcopy(row)
            else:
                # History contains past settlements only. Receipt age is for
                # the request, not misleadingly the age of the settled rate.
                if not isinstance(data,list) or not data or len(data)>10:
                    raise Invalid("history")
                public.check_fields(name,data)
                if any(type(x["fundingTime"]) is not int or x["fundingTime"]>at for x in data):
                    raise Invalid("future settlement")
                if len({x["fundingTime"] for x in data})!=len(data):
                    raise Invalid("duplicate settlement")
                stamp=received
                result=deepcopy(max(data,key=lambda x:x["fundingTime"]))
            if not 0<=at-stamp<=FIELDS[name]:
                raise Invalid("stale/future")
            self.observed[name]=(session,stamp,result)
            return True
        except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, IndexError):
            return False

    def view(self, observation, session):
        at=core.now()
        if observation.ws is None or session!=observation.generation:
            return {"ready":False,"reason":"session","publish":False}
        if any(name not in self.observed or self.observed[name][0]!=session
               or not 0<=at-self.observed[name][1]<=ttl for name,ttl in FIELDS.items()):
            return {"ready":False,"reason":"risk inputs missing/stale","publish":False}
        premium=self.observed["premiumIndex"][2]
        settled=self.observed["fundingRate"][2]
        if premium["nextFundingTime"]<=at or settled["fundingTime"]>at:
            return {"ready":False,"reason":"funding rollover","publish":False}
        if not observation.capture_gate(session)["ready"]:
            return {"ready":False,"reason":"market admission failed","publish":False}
        if self.profile is None:
            return {"ready":False,"reason":"risk profile not configured","publish":False}
        return {"ready":True,"contract":deepcopy(self.observed["contracts"][2]),
                "funding":{"indicative":premium["lastFundingRate"],"settlement":premium["nextFundingTime"],
                           "settled":deepcopy(settled),"future":None},
                "profile":self.profile.model_dump(mode="json"),"publish":False}
