"""Exact original ready/ready premium prefetch disagreement only.
Withhold current, no refresh until both original endpoints report due.
Never replace original expiry, funding, causality or risk gate."""
from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1]);s=p.read_bytes()
assert hashlib.sha256(s).hexdigest()=='ffe7d497452f6a9ce068de2debc355ec7e6d48f7d195ec34e66cd0c19f6712e9'
text=s.decode()
anchor='''                lo,hi=bound
                periods={k for k in STEPS if boundary(k,lo)!=boundary(k,hi)}'''
assert text.count(anchor)==1
insert='''                lo,hi=bound
                # EXACT ready/ready proactive premium refresh lead boundary.
                # The old premium remains valid at both original endpoints.
                # No current or early REST/prepare/finalize on disagreement.
                from risk_inputs import FIELDS
                a,b=replies
                p,z=(o.risk.observed.get("premiumIndex") for o in self.workers)
                ready={"ready":True,"reason":"same-session rolling observation","publish":False,
                       "frame_count":self.next,"periods":len(STEPS),"needs":[],"diagnostic":"READY"}
                if (a==ready and b==dict(ready,needs=["risk:premiumIndex"]) and
                    all(o.observation is not None for o in self.workers) and
                    all(boundary(k,lo)==boundary(k,hi) and all(o.observation.latest.get(k)==boundary(k,lo) for o in self.workers) for k in STEPS) and
                    type(p) is tuple and type(z) is tuple and len(p)==len(z)==3 and
                    p[0]==self.workers[0].observation.generation and z[0]==self.workers[1].observation.generation and
                    type(p[1]) is int and type(z[1]) is int and p[2]==z[2] and type(p[2]) is dict and
                    type(p[2].get("nextFundingTime")) is int and p[2]["nextFundingTime"]>hi and
                    p[1]<=z[1]<=lo<=hi and self.env.exact_pair(p[1],z[1]) and
                    0<=lo-p[1]<FIELDS["premiumIndex"]-50000<=hi-z[1] and hi-p[1]<=FIELDS["premiumIndex"] and
                    self.workers[0].refresh_needs(lo)==[] and self.workers[1].refresh_needs(hi)==["risk:premiumIndex"]):
                    for o in self.workers:
                        o.prepared=None
                        o.checkpoint_ready=False
                    return self.receipt("conditional premium refresh lead boundary waiting, no refresh before both endpoints due",
                                        conditional_current=False,needs=[],diagnostic="MARKET_BOUNDARY_WAIT")
                periods={k for k in STEPS if boundary(k,lo)!=boundary(k,hi)}'''
p.write_text(text.replace(anchor,insert))
