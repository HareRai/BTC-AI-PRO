"""Offline-only exercise of TWO original ContinuousObservation states.
No real-time engine, no journal, never returns candidate/private risk values.
A fixed UTC-origin envelope is chosen BEFORE any market input. It must
enclose all actual prior authenticated reference intervals; no retiming
after a frame is accepted. Separate raw wall/monotonic checks preserve
original pacing, deadlines, sequence and quote causality.
"""
from copy import deepcopy
from contextlib import nullcontext
from dataclasses import dataclass
from interval_study import require,integer,epoch,mono
from projection_study import Point,build_hull
from fixed_envelope_study import FixedEnvelope,conservative_transforms
from market_projection_study import raw_points
from reference_clock import frame_points,ORDER
from continuous_observation import ContinuousObservation,HEARTBEAT,HANDOFF,GAP,READ_BUDGET
from app.archive import boundary
from app.market import STEPS
from risk_inputs import FIELDS
from live_replay import MAX_FRAME,MAX_FRAMES,MAX_BYTES
from live_core import TTL

CLOCK_KEYS=('requested','requestedElapsed','received','receivedElapsed')

def initial_envelope(g,session,origin,prior_refs,margin):
    # Research callers must predeclare a policy. No default/fitting to
    # market values; reject unbounded widening.
    require(integer(margin) and 0<=margin<=100,'predeclared margin')
    h=build_hull([origin],prior_refs,g)
    lo,hi=h.low-margin,h.high+margin
    require(0<hi-lo<=300 and origin.wall-5000<=lo<=hi<=origin.wall+5000,'fixed envelope width')
    return FixedEnvelope(g,session,origin,lo,hi)

def page_points(page):
    return [Point(page['requested'],page['requestedElapsed']),Point(page['received'],page['receivedElapsed'])]

def initial_pages(packet,periods):
    out=[]
    for k in reversed(tuple(STEPS)):
        if k=='1m':out.extend((n,packet['riskInputs'][n]) for n in ('contracts','premiumIndex','fundingRate'))
        out.extend((k,v) for v in periods[k])
    require(tuple(k for k,v in out)==ORDER,'initial exact raw order')
    return out

def update_pages(updates):
    require(type(updates) is list and len(updates)<=19,'REST batch')
    result=[]
    for u in updates:
        require(type(u) is dict and u['name'] in (*STEPS,*FIELDS),'unknown update')
        if u['kind']=='period':
            require(set(u)=={'kind','name','pair'} and u['name'] in STEPS and type(u['pair']) is list and len(u['pair'])==2,'raw pair shape')
            result.extend((u['name'],v) for v in u['pair'])
        elif u['kind']=='risk':
            require(set(u)=={'kind','name','value'} and u['name'] in FIELDS,'risk shape')
            result.append((u['name'],u['value']))
        else:raise ValueError('unknown update')
    require(len(result)<=19,'original REST count cap')
    return result

FOUR_HOUR_MIN_SETTLE=22000

def require_research_4h_floor(updates,env):
    # Actual 4h pair at +9.004/+12.505s had DIFFERENT just-closed row.
    # 22s is a conservative additional minimum borrowed from the already
    # measured other-period policy, NOT evidence 4h has settled by 22s.
    # Both original strict independent reads still must agree. Only the
    # first original request is scheduled later; no retry or retiming.
    for u in updates:
        if u['kind']=='period' and u['name']=='4h':
            a=u['pair'][0];q=env.at(Point(a['requested'],a['requestedElapsed']))
            require(all(boundary('4h',t)==a['end'] and t-a['end']>=FOUR_HOUR_MIN_SETTLE
                        for t in (a['requested'],*q)),'4h research first read before conservative settlement floor')

class RawReadLedger:
    def __init__(self,env):
        self.env=env;self.last=None;self.starts=[];self.local_stamp_pairs=set()
    def check(self,pages,cutoff):
        """Raw original pacing/limits AND entire endpoint boundary/risk check.
        No extra request is created. Audit only supplied original material.
        """
        last=self.last;starts=list(self.starts);stamps=set(self.local_stamp_pairs)
        end=self.env.at(cutoff)
        for label,page in pages:
            require(type(page) is dict and all(integer(page[k]) for k in CLOCK_KEYS),'raw REST keys')
            a,b=page_points(page);qa,qb=self.env.at(a),self.env.at(b)
            require(a.wall<=b.wall<=cutoff.wall and a.elapsed<=b.elapsed<=cutoff.elapsed and
                    0<=b.wall-a.wall<=12000 and 0<=b.elapsed-a.elapsed<=10000 and
                    abs((b.wall-a.wall)-(b.elapsed-a.elapsed))<=5 and
                    cutoff.wall-a.wall<=READ_BUDGET and cutoff.elapsed-a.elapsed<=READ_BUDGET,'original raw REST duration/age')
            if last:
                previous_start,previous_end=last
                require(a.elapsed-previous_start.elapsed>=GAP and a.wall-previous_start.wall>=GAP and
                        a.elapsed>previous_end.elapsed and a.wall>previous_end.wall,'original raw REST pacing/order')
            starts=[t for t in starts if t>a.elapsed-READ_BUDGET];require(len(starts)<19,'original rolling read quota')
            starts.append(a.elapsed);last=(a,b);stamps.update((qa,qb))
            if label in STEPS:
                require(all(boundary(label,t)==page['end'] for t in (*qa,*qb,*end)),'raw interval closed boundary disagreement')
            elif label=='fundingRate':
                require(all(epoch(row['fundingTime']) and row['fundingTime']<=qb[0] for row in page['raw']['data']),'funding future')
            elif label=='premiumIndex':
                row=page['raw']['data'];t=row.get('time')
                if t is not None:require(epoch(t) and t<=qb[0] and end[1]-t<=TTL[label],'premium future/stale')
                require(epoch(row['nextFundingTime']) and row['nextFundingTime']>end[1],'next funding ambiguous')
            else:require(end[1]-qb[0]<=3600000,'contract stale')
        self.last=last;self.starts=starts;self.local_stamp_pairs=stamps

def transient_delta(packet,env,index):
    p=deepcopy(packet);p['startWall']=(env.low,env.high)[index]
    p['wall']=env.at(Point(packet['wall'],packet['elapsed']))[index]
    for original,current in zip(packet['frames'],p['frames']):
        current['wall']=env.at(Point(original['wall'],original['elapsed']))[index]
    for (_,original),(_,current) in zip(update_pages(packet['updates']),update_pages(p['updates'])):
        for key,m in (('requested','requestedElapsed'),('received','receivedElapsed')):
            current[key]=env.at(Point(original[key],original[m]))[index]
    return p

def equal_private_economics(a,b,stamp_pairs,observed_pair):
    """No reconstruction: compare original private rehearsal objects.
    Only explicitly known local clock coordinates may differ, and then only
    by the corresponding immutable native receipt endpoint pair; no field
    based on exchange time, prices, rules, profile, strategy, hashes, funding
    or risk may change. Both original validators must already have accepted.
    """
    if type(a) is not dict or type(b) is not dict or set(a)!=set(b) or set(a)!={'ticket','limits','quote','at'}:return False
    aa,bb=deepcopy(a),deepcopy(b)
    try:
        if (aa.pop('at'),bb.pop('at'))!=observed_pair:return False
        t,u=aa['ticket'],bb['ticket']
        if (t.pop('created'),u.pop('created'))!=observed_pair:return False
        if (t.pop('next_check'),u.pop('next_check'))!=(observed_pair[0]+2000,observed_pair[1]+2000):return False
        def coord(v,w,k):
            l,h=v.pop(k),w.pop(k)
            if l!=h and (l,h) not in stamp_pairs:raise ValueError('unproved local-coordinate difference')
        coord(t,u,'available')
        checked=(t['contract'].pop('checked'),u['contract'].pop('checked'))
        if checked not in stamp_pairs:raise ValueError('contract receipt timestamps not proven')
        if set(t['evidence'])!=set(u['evidence']):return False
        for label in t['evidence']:coord(t['evidence'][label],u['evidence'][label],'available')
    except (KeyError,TypeError,ValueError,AttributeError):return False
    return aa==bb

@dataclass(frozen=True)
class ObservedInterval:
    """Two conservative coordinate hypotheses from one actual worker raw
    wall observation and prior native-relative mapping, NOT two native
    timestamp readings. A later genuine native callback must independently
    enclose at least one plausible instant before a result can be counted."""
    wall:int
    low_elapsed:int
    high_elapsed:int
    def points(self):
        require(epoch(self.wall) and mono(self.low_elapsed) and mono(self.high_elapsed) and
                self.low_elapsed<=self.high_elapsed,'worker elapsed interval')
        return [Point(self.wall,self.low_elapsed),Point(self.wall,self.high_elapsed)]

def observation_points(p):
    if type(p) is Point:return [p]
    require(type(p) is ObservedInterval,'mapped worker observation')
    return p.points()

class DualContinuousStudy:
    def __init__(self,env,*,exact_closed_cache=False):
        require(type(exact_closed_cache) is bool,'explicit exact cache study mode')
        self.env=env;self.workers=[ContinuousObservation(dual=True),ContinuousObservation(dual=True)]
        self.exact_closed_cache=exact_closed_cache;self.engines=[]
        self.ledger=RawReadLedger(env);self.active=False;self.current=False;self.cutoff=None;self.next=0;self.last_observed=None
    @staticmethod
    def receipt(reason,**kw):return {'reason':reason,'ready':False,'publish':False,**kw}
    def close(self,reason):
        for worker in self.workers:worker.close()
        self.active=False;self.current=False;self.engines=[]
        return self.receipt(reason)
    def start(self,packet,periods,profile,refs):
        if self.cutoff is not None:return self.close('single native session only')
        try:
            pts=raw_points(packet,periods)
            views=conservative_transforms(self.env,packet,periods,pts,refs)
            self.cutoff=Point(packet['wall'],packet['elapsed']);self.next=len(packet['frames'])
            self.ledger.check(initial_pages(packet,periods),self.cutoff)
            results=[o.start(a,b,deepcopy(profile)) for o,(a,b) in zip(self.workers,views)]
            require(results[0]==results[1] and results[0]=={'ready':False,'publish':False,'reason':'awaiting current same-session checkpoint'} and all(o.observation is not None for o in self.workers),'original initial risk/market endpoint disagreement')
            if self.exact_closed_cache:
                from exact_closed_cache import new_engine,warm_closed_cache
                self.engines=[new_engine(),new_engine()]
                initial=self.env.at(self.cutoff)
                for i,o in enumerate(self.workers):
                    require(warm_closed_cache(o,self.engines[i],initial[i]),'exact closed-only cache warm')
            self.active=True
            return self.receipt('conditional initial two original states, not current',conditional_initial=True,
                                **({'conditional_exact_cache_warm':True} if self.exact_closed_cache else {}))
        except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError):return self.close('raw or dual initial refused')
    def _observed(self,p,refs):
        pts=observation_points(p)
        lo,hi=pts[0],pts[-1]
        require(self.active and all(q.wall>=self.cutoff.wall and q.elapsed>=self.cutoff.elapsed and
                q.wall-self.cutoff.wall<=HANDOFF and q.elapsed-self.cutoff.elapsed<=HANDOFF and
                abs((q.wall-self.cutoff.wall)-(q.elapsed-self.cutoff.elapsed))<=10 for q in pts),'original actual handoff')
        if self.last_observed is not None:
            require(lo.wall>=self.last_observed.wall and lo.elapsed>=self.last_observed.elapsed,'observed raw order')
        # No callback narrowing or new late source sample may reduce the
        # interval used for an earlier original decision.
        self.env.verify(self.env.session,[self.cutoff,*pts],refs);self.last_observed=hi
        return self.env.at(lo)[0],self.env.at(hi)[1]
    def step(self,packet,observed,refs):
        self.current=False
        try:
            require(type(packet) is dict and set(packet)=={'session','startWall','startElapsed','wall','elapsed','first','active','frames','updates','admissionMode'} and self.active and packet['active'] is True and packet['session']==self.env.session and packet['admissionMode']=='closed-dual-v1' and
                    (packet['startWall'],packet['startElapsed'])==(self.env.origin.wall,self.env.origin.elapsed) and packet['first']==self.next,'raw session or sequence')
            s=Point(packet['wall'],packet['elapsed']);prev=self.cutoff
            require(prev.wall<=s.wall<=prev.wall+HEARTBEAT and prev.elapsed<s.elapsed<=prev.elapsed+HEARTBEAT,'raw checkpoint age')
            points=[prev,s,*observation_points(observed)];last=prev;size=0
            require(type(packet['frames']) is list and len(packet['frames'])<=MAX_FRAMES,'raw frame cap')
            for f in packet['frames']:
                require(set(f)=={'wall','elapsed','raw'} and type(f['raw']) is str,'raw frame shape')
                p=Point(f['wall'],f['elapsed']);n=len(f['raw'].encode('utf8'));size+=n
                require(last.wall<=p.wall<=s.wall and last.elapsed<=p.elapsed<=s.elapsed and n<=MAX_FRAME and size<=MAX_BYTES,'raw frame size/order')
                points.append(p);last=p
            pages=update_pages(packet['updates'])
            for _,page in pages:points.extend(page_points(page))
            points.sort(key=lambda p:(p.elapsed,p.wall))
            self.env.verify(self.env.session,points,refs)
            if packet['frames']:frame_points(packet,self.env) # original strict per-frame exact causality
            self.ledger.check(pages,s)
            require_research_4h_floor(packet['updates'],self.env)
            self.cutoff=s;self.next+=len(packet['frames']);bound=self._observed(observed,refs)
            replies=[o.step(transient_delta(packet,self.env,i),bound[i]) for i,o in enumerate(self.workers)]
            require(all(o.observation is not None for o in self.workers) and
                    all(r.get('publish') is False and r.get('frame_count')==self.next for r in replies),'dual step disagrees or revoked')
            if replies[0]!=replies[1]:
                # At an authenticated time interval crossing a close boundary,
                # the lower original state may still see old closed history as
                # current while the upper state already needs the just-closed
                # periods. Keep BOTH states and acknowledge raw sequence ONLY.
                # No early REST acquisition, no prepare/finalize, no current.
                lo,hi=bound
                periods={k for k in STEPS if boundary(k,lo)!=boundary(k,hi)}
                a,b=replies
                needs=b.get('needs')
                require(bool(periods) and a=={'ready':True,'reason':'same-session rolling observation','publish':False,
                        'frame_count':self.next,'periods':len(STEPS),'needs':[],'diagnostic':'READY'} and
                        b=={'ready':False,'reason':'current market/risk not verified','publish':False,
                            'frame_count':self.next,'needs':needs,'diagnostic':'MARKET_GAP'} and type(needs) is list and
                        len(needs)==len(periods) and set(needs)=={'period:'+k for k in periods} and
                        all(o.observation.latest.get(k)==boundary(k,lo) for o in self.workers for k in periods),
                        'dual step disagrees or revoked')
                for o in self.workers:
                    o.prepared=None
                    o.checkpoint_ready=False
                return self.receipt('conditional close boundary waiting, no refresh before both endpoints cross',
                                    conditional_current=False,needs=[],diagnostic='MARKET_BOUNDARY_WAIT')
            self.current=replies[0].get('ready') is True
            require(replies[0].get('frame_count')==self.next,'exact raw sequence receipt')
            return self.receipt('conditional both original states agree',conditional_current=self.current,
                                needs=replies[0].get('needs',[]),diagnostic=replies[0].get('diagnostic'))
        except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError):return self.close('raw or dual step refused')
    def prepare(self,observed,refs):
        try:
            require(self.current,'no dual current receipt')
            bounds=self._observed(observed,refs)
            replies=[];metrics=[]
            if self.exact_closed_cache:
                from exact_closed_cache import original_engine_owner,counters,delta
            for i,o in enumerate(self.workers):
                # Original prepare still reruns current observation/risk,
                # analysis validity and signal calculation for each endpoint.
                # Reuse only exact immutable original indicator inputs.
                engine=self.engines[i] if self.exact_closed_cache else None
                before=counters(engine) if engine else None
                with original_engine_owner(engine) if engine else nullcontext():
                    replies.append(o.prepare_private(bounds[i]))
                if engine:
                    m=delta(before,counters(engine));require(m['appends']==0 and m['errors']==0,'exact original cache refused or changed')
                    metrics.append(m)
            require(replies[0]==replies[1] and replies[0].get('ready') is False and replies[0].get('publish') is False,'dual prepare disagrees')
            return self.receipt('conditional both original prepare states',conditional_prepared=replies[0].get('prepared') is True,
                                **({'exact_cache_metrics':metrics} if self.exact_closed_cache else {}))
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return self.close('dual prepare refused')
    def finalize(self,observed,refs):
        try:
            require(self.current,'no dual current receipt')
            bounds=self._observed(observed,refs)
            replies=[o.finalize_private(bounds[i]) for i,o in enumerate(self.workers)]
            a,b=replies
            require(all(x.get('ready') is False and x.get('publish') is False for x in replies) and
                    a.get('reason')==b.get('reason') and a.get('independent_candidate')==b.get('independent_candidate'),'dual finalize disagrees')
            completed=type(a.get('independent_candidate')) is bool
            candidate=a.get('independent_candidate') is True
            if candidate:
                require(equal_private_economics(a.get('rehearsal'),b.get('rehearsal'),self.ledger.local_stamp_pairs,bounds),'private economic or evidence disagreement')
            # No tickets, profile, prices, or trade recommendation returned.
            return self.receipt('conditional identical original private state only',conditional_decision_completed=completed,conditional_candidate_agreement=candidate)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):return self.close('dual finalize refused')
