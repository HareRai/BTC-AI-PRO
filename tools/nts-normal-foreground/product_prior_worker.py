"""Local prospective normal-product worker only.
Explicit profile, no default/synthetic fallback. No candidate/ticket leaves
Python and no strategy publication. Negative original bounded explanation
can be consumed once by the native owner after its exact worker callback;
original native current/ACK/owner/time and actual UI lifecycle are still
mandatory. Positive candidates intentionally withheld until both real
native rollback and private-only payload transfer are independently proven.
This file is not wired to the shipping APK or isolated test workflow.
"""
from interval_study import require,integer
from projection_study import Point
from reference_clock import packet_span
from product_rolling_worker_base import RollingWorkerStudy
from prior_dual_guard import PriorDualStudy
from private_profile_contract import parse_explicit_profile
from dual_display_contract import compared_explanation
from two_phase_eval import analysis_snapshot

class ProductPriorDualStudy(PriorDualStudy):
    def __init__(self,env,*,exact_closed_cache=True):
        super().__init__(env,exact_closed_cache=exact_closed_cache)
        self._first_bounds=None;self._frozen=None

    def close(self,reason):
        self._first_bounds=None;self._frozen=None
        return super().close(reason)

    def prepare(self,observed,refs):
        self._first_bounds=None;self._frozen=None
        r=super().prepare(observed,refs)
        if self.active and r.get('conditional_prepared') is True:self._first_bounds=self.bound
        return r

    def step(self,packet,observed,refs):
        self._frozen=None
        return super().step(packet,observed,refs)

    def finalize(self,observed,refs):
        self._frozen=None
        # Preserve the ORIGINAL private decision output exactly. Observe it
        # only for already-bounded explanation; original dual finalize still
        # performs original engine/economic checks and cross-endpoint guard.
        priors=[o.prepared for o in self.workers]
        original=[o.finalize_private for o in self.workers];receipts=[None,None]
        def wrap(i):
            def call(at):
                v=original[i](at);receipts[i]=v;return v
            return call
        try:
            for i,o in enumerate(self.workers):o.finalize_private=wrap(i)
            r=super().finalize(observed,refs)
        finally:
            for i,o in enumerate(self.workers):o.finalize_private=original[i]
        try:
            if (self.active and r.get('conditional_decision_completed') is True and
                r.get('conditional_candidate_agreement') is False and self._first_bounds is not None):
                views=[analysis_snapshot(p,a,t) for p,a,t in zip(priors,receipts,self.bound)]
                self._frozen=compared_explanation(views,self._first_bounds,self.bound,self.cutoff.wall//60000,
                    completed=True,candidate=False,rollback_agreed=False)
            # Positive result is deliberately never exposed by this port.
            return r
        finally:self._first_bounds=None

    def take_frozen(self):
        v=self._frozen;self._frozen=None;return v

class ProductWorkerStudy(RollingWorkerStudy):
    def __init__(self,*,exact_closed_cache=True):
        super().__init__(exact_closed_cache=exact_closed_cache)
        self._profile=None;self._revision=None;self._owner_generation=None
        self._pending_view=None;self._readable_view=None

    def configure_explicit(self,raw,revision,owner_generation):
        require(not self.closed and self._profile is None and self.chain is None and
                self.dual is None and not self.prefix and self.pending is None and
                integer(revision) and revision>=0 and integer(owner_generation) and owner_generation>0,
                'single explicit original user profile before market')
        self._profile=parse_explicit_profile(raw)
        self._revision=revision;self._owner_generation=owner_generation
        return {'profile_accepted':True,'ready':False,'publish':False}

    def _new_dual(self):
        return ProductPriorDualStudy(self.env,exact_closed_cache=self.exact_closed_cache)

    def initial(self,envelope):
        require(self._profile is not None and not self.closed and self.dual is None and
                type(envelope) is dict and set(envelope)=={'scope','phase','packet','periods','proof'} and
                envelope['scope']=='nonpublishing-native-nts-market-v1','explicit profile or initial envelope')
        phase=envelope['phase']
        require(phase in ('prefix','full'),'exact initial phase')
        if phase=='prefix':return super().initial(envelope) # original prefix never uses default profile
        require(self.prefix,'exact prefix before full')
        packet,periods=envelope['packet'],envelope['periods']
        w,m,ew,em=packet_span(packet);cutoff=Point(ew,em)
        self.proof(envelope['proof'],packet['session'],cutoff,15000)
        require((w,m)==(self.env.origin.wall,self.env.origin.elapsed),'native start identity')
        self.dual=self._new_dual()
        # Use only the model validated from the explicit native input; unlike
        # isolated worker's fixture, no mutable global SETTINGS fallback.
        v=self.dual.start(packet,periods,self._profile.model_dump(mode='json'),self.refs)
        require(v.get('conditional_initial') is True,'dual original initial refusal')
        return dict(v,conditional_both_endpoints_accept=True,utc_authority_established=False)

    def evaluate(self,mode,serial,data,web):
        self._pending_view=None;self._readable_view=None
        r=super().evaluate(mode,serial,data,web)
        if mode=='finalize':
            view=self.dual.take_frozen()
            if view is not None:self._pending_view=(serial,self.env.session,self._revision,self._owner_generation,view)
            # Availability has no current/publish authority and reveals no view.
            # Native must still establish exact final callback and original ACK.
            r=dict(r,frozen_available=self._pending_view is not None)
        return r

    def callback(self,serial,after,wall_after):
        r=super().callback(serial,after,wall_after)
        if self._pending_view is not None:
            require(self._pending_view[0]==serial,'exact frozen explanation callback')
            self._readable_view=self._pending_view;self._pending_view=None
        # No response data before native exact ACK/owner/time verification.
        return r

    def take_frozen(self,serial,session,revision,owner_generation):
        v=self._readable_view;self._readable_view=None
        require(not self.closed and self.dual is not None and self.dual.active and
                self.dual.current and self.pending is None and v is not None and
                (serial,session,revision,owner_generation)==v[:4] and
                all(integer(x) for x in (serial,session,revision,owner_generation)),
                'exact single-use frozen explanation identity')
        return v[4] # already explicitly current=False, publish=False

    def fail(self,reason):
        self._profile=None;self._revision=None;self._owner_generation=None
        self._pending_view=None;self._readable_view=None
        # Private user input or original Python internals must never appear
        # in error text. No fallback to synthetic fixture.
        return super().fail('product worker refused')

def dispatch_product(study,mode,raw,metadata):
    return _dispatch_product(study,mode,raw,metadata,ProductWorkerStudy)

def _dispatch_product(study,mode,raw,metadata,expected_type):
    """Prospective ONLY, native-private bridge, never a DOM/global API.
    Native epoch/current proof must still guard every call, and a result is
    never current until actual native original acknowledgement revalidates."""
    from product_rolling_worker_base import dispatch_raw
    from private_profile_contract import _unique,_no_constant
    import json
    try:
        require(type(study) is expected_type and type(raw) is str and
                type(metadata) is dict,'native product envelope')
        if mode=='configure_explicit':
            require(set(metadata)=={'revision','owner_generation'} and
                    all(integer(v) and 0<=v<=9007199254740991 for v in metadata.values()),'native owner revision')
            return study.configure_explicit(raw,metadata['revision'],metadata['owner_generation'])
        if mode=='take_frozen':
            require(metadata=={} and 0<len(raw)<=512,'native frozen view envelope')
            value=json.loads(raw,object_pairs_hook=_unique,parse_constant=_no_constant)
            require(type(value) is dict and set(value)=={'serial','session','revision','owner_generation'} and
                    all(integer(v) and 0<=v<=9007199254740991 for v in value.values()),'native view identity')
            v=study.take_frozen(**value)
            return dict(v,ready=False)
        if mode=='revoke':
            require(metadata=={} and raw=='{}','native revoke shape')
            return study.fail('native revoke')
        return dispatch_raw(study,mode,raw,metadata)
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,ArithmeticError,UnicodeError):
        return study.fail('product native bridge refused')
