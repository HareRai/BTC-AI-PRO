"""Local only. Reject-only cross-endpoint bounds for the prior-point
experiment. Original engine/reconciliation/profiles remain unchanged.
No new live/native acceptance or publication. Cross-endpoint checks can
refuse even when both individual views happen to accept."""
import json
import live_core as core
from projection_study import Point
from interval_study import require
from dual_continuous_study import (DualContinuousStudy,RawReadLedger,page_points,observation_points)
from continuous_observation import GAP,READ_BUDGET,HANDOFF,HEARTBEAT
from risk_inputs import FIELDS
from app.strategy.config import DEFAULT

def worst_age(now,earlier,limit):
    require(type(now) is tuple and type(earlier) is tuple and
            len(now)==len(earlier)==2 and earlier[0]<=earlier[1] and now[0]<=now[1] and
            now[1]-earlier[0]<=limit,'cross-endpoint age/deadline')

class CrossFrameLedger:
    """Only after exact original raw/source validation. Additional worst-age
    check of the unchanged original ACK/heartbeat deadlines. Never grants
    ACK, market readiness, or acknowledgement independently."""
    def __init__(self,env):
        self.env=env;self.acked=False;self.ping=env.origin
    def check(self,packet):
        for f in packet['frames']:
            at=self.env.at(Point(f['wall'],f['elapsed']))
            if not self.acked:worst_age(at,self.env.at(self.env.origin),20000)
            worst_age(at,self.env.at(self.ping),HEARTBEAT)
            if f['raw']=='Ping':self.ping=Point(f['wall'],f['elapsed'])
            else:
                z=json.loads(f['raw'])
                if z.get('id')==core.TOPIC and z.get('data') in (None,[]):self.acked=True
        worst_age(self.env.at(Point(packet['wall'],packet['elapsed'])),self.env.at(self.ping),HEARTBEAT)

class CrossReadLedger(RawReadLedger):
    def check(self,pages,cutoff):
        last=self.last
        for _,row in pages:
            a,b=page_points(row);x,y=self.env.at(a),self.env.at(b)
            worst_age(y,x,12000)
            worst_age(self.env.at(cutoff),x,READ_BUDGET)
            if last is not None:
                pa,pb=last;old=self.env.at(pa);received=self.env.at(pb)
                require(x[0]-old[1]>=GAP and x[0]>received[1],'cross-endpoint REST pace/order')
            last=(a,b)
        super().check(pages,cutoff)

class PriorDualStudy(DualContinuousStudy):
    def __init__(self,env,*,exact_closed_cache=False):
        super().__init__(env,exact_closed_cache=exact_closed_cache)
        self.ledger=CrossReadLedger(env);self.frame_ledger=CrossFrameLedger(env);self.bound=None;self.prepared_bound=None
    def _observed(self,p,refs):
        super()._observed(p,refs)
        pts=observation_points(p);b=self.env.observed_range(pts[0],pts[-1],refs)
        worst_age(b,self.env.at(self.cutoff),HANDOFF)
        self.bound=b
        return b
    def _local(self,a,b):
        require(self.env.exact_pair(a,b),'unproved corresponding local stamps')
        return a,b
    def _check_current(self,b):
        low,high=self.workers;x,y=low.observation,high.observation
        require(x is not None and y is not None,'original state absent')
        worst_age(b,self._local(x.last_ping,y.last_ping),HEARTBEAT)
        q,z=x.cache['price'],y.cache['price']
        require(q['time']==z['time'] and q['data']==z['data'],'quote source mismatch')
        require(q['time']<=b[0],'absolute quote future')
        worst_age(b,(q['time'],q['time']),DEFAULT.freshness)
        worst_age(b,self._local(q['received'],z['received']),DEFAULT.freshness)
        for label,ttl in FIELDS.items():
            a,c=low.risk.observed[label],high.risk.observed[label]
            if label=='premiumIndex' and a[2].get('time') is not None:
                require(a[2]==c[2] and a[1]==c[1]==a[2]['time']<=b[0],'premium source mismatch')
                stamp=(a[1],c[1])
            else:
                stamp=self._local(a[1],c[1])
            worst_age(b,stamp,ttl)
        return True
    def start(self,packet,periods,profile,refs):
        try:
            r=super().start(packet,periods,profile,refs)
            if self.active:
                self.frame_ledger.check(packet);self._check_current(self.env.at(self.cutoff))
            return r
        except (ValueError,KeyError,TypeError,AttributeError):return self.close('cross-endpoint initial age/order refused')
    def step(self,packet,observed,refs):
        try:
            last=self.cutoff;r=super().step(packet,observed,refs)
            if self.active:
                self.frame_ledger.check(packet)
                worst_age(self.env.at(self.cutoff),self.env.at(last),HEARTBEAT)
                if self.current:self._check_current(self.bound)
            return r
        except (ValueError,KeyError,TypeError,AttributeError):return self.close('cross-endpoint current age/order refused')
    def prepare(self,observed,refs):
        self.prepared_bound=None
        try:
            r=super().prepare(observed,refs)
            if self.active and r.get('conditional_prepared'):
                self._check_current(self.bound);self.prepared_bound=self.bound
            return r
        except (ValueError,KeyError,TypeError,AttributeError):return self.close('cross-endpoint prepare age refused')
    def finalize(self,observed,refs):
        try:
            r=super().finalize(observed,refs)
            if self.active and r.get('conditional_decision_completed'):
                require(self.prepared_bound is not None,'missing original prepared interval')
                worst_age(self.bound,self.prepared_bound,8000);self._check_current(self.bound)
            return r
        except (ValueError,KeyError,TypeError,AttributeError):return self.close('cross-endpoint finalize age refused')
        finally:self.prepared_bound=None
