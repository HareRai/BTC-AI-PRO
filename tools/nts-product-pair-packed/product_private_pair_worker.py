"""Product worker preparation. Native-private pair staging and prospective separate dispatch only,
not enabled in any packaged JS, no UI, no fixture/default, no journal or publication. An actual
native request wrapper must check genuine original owner, ACK, source and
unchanged deadline before *and* after any future take; this worker cannot
manufacture those facts. The original market/strategy computations are not
replaced or made less strict.
"""
import json
from copy import deepcopy
from interval_study import require, integer
from dual_continuous_study import equal_private_economics
from product_prior_worker import ProductPriorDualStudy, ProductWorkerStudy


def identity(serial,session,revision,owner):
    v=(serial,session,revision,owner)
    require(all(integer(x) and 0<=x<=9007199254740991 for x in v) and
            serial>0 and session>0 and owner>0,'pair identity')
    return v


def exact_private_pair(receipts,stamps,bounds):
    require(type(receipts) is list and len(receipts)==2 and type(bounds) is tuple and
            len(bounds)==2 and all(integer(x) and x>0 for x in bounds) and bounds[0]<=bounds[1],
            'bounded exact pair')
    legs=[]
    for r in receipts:
        require(type(r) is dict and r.get('ready') is False and r.get('publish') is False and
                r.get('independent_candidate') is True,'original candidate required')
        leg=r.get('rehearsal')
        require(type(leg) is dict and set(leg)=={'ticket','limits','quote','at'} and
                all(type(leg[k]) is dict for k in ('ticket','limits','quote')) and integer(leg['at']),
                'original rehearsal only')
        # No default=str here: native wire requires exact JSON-compatible values.
        encoded=json.dumps(leg,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        require(len(encoded)<=120000,'private leg bound')
        legs.append(deepcopy(leg))
    require(equal_private_economics(*legs,stamps,bounds),'pair economics disagreement')
    raw=json.dumps(legs,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    require(len(raw)<=240000,'private pair bound')
    return raw


class WorkerPairInbox:
    """One exact original finalize callback, one private opaque string. No
    assertion of native current proof; no callback is inferred from a take."""
    def __init__(self):self.revoke()
    def revoke(self):self.entry=None
    def stage(self,key,raw):
        self.revoke()
        require(identity(*key)==key and type(raw) is str and 0<len(raw)<=240000,'pair staging')
        self.entry=(key,raw,False)
    def confirm(self,key,callback):
        e=self.entry;self.revoke()
        require(e is not None and e[0]==key and e[2] is False and
                callback=={'callback_verified':True,'ready':False,'publish':False},'original pair callback')
        self.entry=(key,e[1],True)
    def take(self,key):
        e=self.entry;self.revoke()
        require(e is not None and e[0]==key and e[2] is True,'single-use private pair')
        return e[1]


class ProductPairDualStudy(ProductPriorDualStudy):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self._pair=None
    def close(self,reason):
        self._pair=None;return super().close(reason)
    def step(self,*args):
        self._pair=None;return super().step(*args)
    def prepare(self,*args):
        self._pair=None;return super().prepare(*args)
    def finalize(self,observed,refs):
        self._pair=None
        originals=[o.finalize_private for o in self.workers];captured=[None,None]
        def wrap(i):
            def observe(at):
                v=originals[i](at);captured[i]=v;return v
            return observe
        try:
            for i,o in enumerate(self.workers):o.finalize_private=wrap(i)
            r=super().finalize(observed,refs)
        finally:
            for i,o in enumerate(self.workers):o.finalize_private=originals[i]
        if (self.active and self.current and r.get('conditional_decision_completed') is True and
                r.get('conditional_candidate_agreement') is True):
            # Both original finalize calls and all additional prior bounds
            # must have agreed before retaining any private result.
            self._pair=exact_private_pair(captured,self.ledger.local_stamp_pairs,self.bound)
        return r
    def detach_pair(self):
        raw=self._pair;self._pair=None;return raw


class ProductPairWorkerStudy(ProductWorkerStudy):
    def __init__(self,**kwargs):
        super().__init__(**kwargs);self._pair_inbox=WorkerPairInbox()
    def _new_dual(self):
        return ProductPairDualStudy(self.env,exact_closed_cache=self.exact_closed_cache)
    def calibrate(self,*args):
        self._pair_inbox.revoke();return super().calibrate(*args)
    def initial(self,*args):
        self._pair_inbox.revoke();return super().initial(*args)
    def evaluate(self,mode,serial,data,web):
        self._pair_inbox.revoke()
        r=super().evaluate(mode,serial,data,web)
        if mode=='finalize':
            raw=self.dual.detach_pair()
            if raw is not None:
                self._pair_inbox.stage(identity(serial,self.env.session,self._revision,self._owner_generation),raw)
        return r # original bounded nonpublishing receipt; no raw pair here
    def callback(self,serial,after,wall_after):
        try:
            r=super().callback(serial,after,wall_after)
            if self._pair_inbox.entry is not None:
                self._pair_inbox.confirm(identity(serial,self.env.session,self._revision,self._owner_generation),r)
            return r # no pair in callback
        except Exception:
            self._pair_inbox.revoke();raise
    def detach_native_pair(self,serial,session,revision,owner_generation):
        # Not reachable through original dispatch_product or the packaged JS/native transport.
        # Future Java caller must enforce real native proof/callback/deadline.
        try:
            require(not self.closed and self.dual is not None and self.dual.active and self.dual.current and
                    self.pending is None,'original current pair state')
            key=identity(serial,session,revision,owner_generation)
            require(key[1:]==(self.env.session,self._revision,self._owner_generation),'current private identity')
            return self._pair_inbox.take(key)
        finally:self._pair_inbox.revoke()
    def fail(self,reason):
        self._pair_inbox.revoke();return super().fail(reason)


def dispatch_pair_product(study,mode,raw,metadata):
    """Prospective separate private worker entry; not yet enabled in any
    packaged JS. Future dedicated native transport MUST guard pair command
    separately before/after and consume in same native rollback operation.
    No native freshness claim is derived from this worker receipt."""
    from product_prior_worker import _dispatch_product
    from private_profile_contract import _unique,_no_constant
    try:
        require(type(study) is ProductPairWorkerStudy,'exact prospective private worker')
        if mode!='take_native_pair':return _dispatch_product(study,mode,raw,metadata,ProductPairWorkerStudy)
        require(metadata=={} and type(raw) is str and 0<len(raw)<=512,'private request shape')
        v=json.loads(raw,object_pairs_hook=_unique,parse_constant=_no_constant)
        require(type(v) is dict and set(v)=={'serial','session','revision','owner_generation'},'private request identity')
        pair=study.detach_native_pair(**v)
        return {'ready':False,'publish':False,'private_only':True,'pair_raw':pair}
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,ArithmeticError,UnicodeError):
        return study.fail('native private pair refused')
