"""OFFLINE conditional interval math for a future independent NTS lab.

No network, keys, clock setting, or runtime import. Authentication is an
input assertion in these synthetic tests, not proof of real authentication.
RFC 8915 authenticates the remote identity, NOT the clock's absolute error.
RFC 5905 root distance is an error estimate, not an unconditional guarantee.
No result in this module authorizes a strategy or market capture.
"""
from dataclasses import dataclass
from interval_study import MAX_AGE, MAX_WIDTH, PPM, GUARD, epoch, mono, integer, require, drift, Interval


@dataclass(frozen=True)
class ConditionalSample:
    generation: str
    uid: str
    returned_uid: str
    origin: str
    authenticated: bool
    leap: int
    stratum: int
    m0: int
    m1: int
    w0: int
    w1: int
    receive_ms: int
    transmit_ms: int
    reference_ms: int
    root_delay_ms: int
    root_dispersion_ms: int
    precision_ms: int


def conditional_interval(s: ConditionalSample, generation, used_uids):
    require(s.generation==generation and bool(generation), 'session generation mismatch')
    require(s.origin=='time.cloudflare.com' and s.authenticated is True, 'unverified origin or authentication')
    require(type(s.uid) is str and len(s.uid)==64 and all(c in '0123456789abcdef' for c in s.uid)
            and s.returned_uid==s.uid and s.uid not in used_uids, 'invalid or replayed uid')
    require(integer(s.leap) and s.leap==0 and integer(s.stratum) and 1<=s.stratum<=15,
            'unsynchronized or leap uncertainty')
    require(mono(s.m0) and mono(s.m1) and epoch(s.w0) and epoch(s.w1),'invalid local coordinates')
    elapsed=s.m1-s.m0
    require(0<elapsed<=300 and abs(s.w1-s.w0-elapsed)<=5,'slow response or wall discontinuity')
    require(all(epoch(x) for x in (s.receive_ms,s.transmit_ms,s.reference_ms)) and
            s.reference_ms<=s.receive_ms<=s.transmit_ms,'invalid server times')
    require(all(integer(x) and 0<=x<=300 for x in (s.root_delay_ms,s.root_dispersion_ms,s.precision_ms)),
            'invalid root uncertainty')
    # Conditional conservatism: known local round-trip, never assume path
    # symmetry. Outward integer rounding plus original candidate 27ms guard
    # and 100 ppm rate bound (assumptions to prove, not device specifications).
    root=(s.root_delay_ms+1)//2+s.root_dispersion_ms+s.precision_ms+GUARD
    pad=drift(elapsed)+1
    require(s.transmit_ms-s.receive_ms<=elapsed+pad,'server processing exceeds local RTT')
    low=s.transmit_ms-root-pad
    high=s.receive_ms+elapsed+root+pad
    require(low<=high and high-low<=MAX_WIDTH,'conditional interval too wide')
    # Same prior 5s bound is reject-only; never alters either endpoint.
    require(s.w1-5000<=low<=high<=s.w1+5000,'local wall disagreement')
    return Interval(s.m1,low,high)


def combine(samples,generation,previous=None):
    require(len(samples)==5,'no exact five samples')
    seen=set(); bounds=[]; last=None
    anchor=samples[-1].m1
    for s in samples:
        if last:
            require(s.m0>=last.m1 and s.m1>last.m1 and s.transmit_ms>last.transmit_ms,
                    'order/discontinuity')
            require(abs((s.w0-last.w0)-(s.m0-last.m0))<=10,'wall/mono discontinuity')
        i=conditional_interval(s,generation,seen)
        seen.add(s.uid); bounds.append(i.at(anchor)); last=s
    low=max(l for l,h in bounds); high=min(h for l,h in bounds)
    require(low<=high and high-low<=MAX_WIDTH,'reference samples conflict')
    if previous:
        a,b=previous.at(anchor)
        require(max(a,low)<=min(b,high),'renewal conflict')
    return Interval(anchor,low,high)
