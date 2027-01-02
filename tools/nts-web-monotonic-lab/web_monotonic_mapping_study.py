"""Offline research: bound an actual WebView/worker evaluation instant in
Android native elapsedRealtime domain. No UTC source here, no clock setting
or publication. Browser performance.now is a relative clock; different
page/worker generations are NEVER interchangeable. Native send/receive
brackets must be real and causally surround the callback. The 1ms precision
guard and 100ppm short-duration relation are explicit conservative model
assumptions to validate on real Android; not new market skew tolerances.
"""
from dataclasses import dataclass
from interval_study import require,integer,epoch
MAX_CALIBRATION_US=20_000
QUANTIZATION_US=1_000
MAX_AGE_US=45_000_000
HANDOFF_US=2_000_000
PHASE_US=8_000_000
RAW_CONTINUITY_MS=5

def pad(delta):return (abs(delta)*100+999999)//1000000

def bounded_native(a,b,w0,w1,limit):
    require(all(integer(v) for v in (a,b,w0,w1)) and a>=0 and b>=a and b-a<=limit and epoch(w0) and epoch(w1) and
            w0<=w1 and abs((w1-w0)*1000-(b-a))<=RAW_CONTINUITY_MS*1000,'raw native bracket')

@dataclass(frozen=True)
class Sample:
    context:str
    before:int
    after:int
    wall_before:int
    wall_after:int
    web_perf:int
    web_wall:int
    def full_bounds(self,limit):
        bounded_native(self.before,self.after,self.wall_before,self.wall_after,limit)
        require(type(self.context) is str and bool(self.context) and integer(self.web_perf) and self.web_perf>=0 and
                epoch(self.web_wall) and self.wall_before<=self.web_wall<=self.wall_after,'web timing/context')
        # Outward bound on native elapsed - measured web performance.
        return self.before-self.web_perf-QUANTIZATION_US,self.after-self.web_perf+QUANTIZATION_US
    def bounds(self):return self.full_bounds(MAX_CALIBRATION_US)

@dataclass(frozen=True)
class Mapping:
    context:str
    anchor:Sample
    low:int
    high:int

def calibrate(samples,context):
    require(type(samples) is list and len(samples)==3 and bool(context),'predeclared three calibration samples')
    previous=None
    bounds=[]
    for s in samples:
        require(type(s) is Sample and s.context==context,'worker context changed')
        lo,hi=s.bounds();bounds.append((lo,hi))
        if previous:
            require(s.before>previous.after and s.web_perf>previous.web_perf and s.web_wall>=previous.web_wall,'calibration order')
            # Native clocks must retain raw wall correspondence; no page
            # reload, suspend, fabricated out-of-order sample, time reset.
            delta=s.before-previous.before
            require(delta<=MAX_AGE_US and abs((s.wall_before-previous.wall_before)*1000-delta)<=10_000,'calibration continuity')
        previous=s
    last=samples[-1];groups=[]
    for s,(a,b) in zip(samples,bounds):
        d=last.web_perf-s.web_perf
        require(0<=d<=MAX_AGE_US,'calibration stale')
        groups.append((a-pad(d),b+pad(d)))
    require(max(l for l,h in groups)<=min(h for l,h in groups),'mapping disagreement')
    # Earlier measurements corroborate; use latest OWN wider interval,
    # no false precision from stale narrowing.
    return Mapping(context,last,*bounds[-1])

def calibrate_many(samples,context):
    """Exactly sixteen predetermined local probes. ALL raw brackets and
    context/clock order checked. Wide callbacks do not confer precision, but
    participate as reject-only consistency bounds. At least three <=20ms
    short callbacks required. No retry or selection based on market data.
    Use latest short's OWN wider interval, NOT a fitted intersection.
    """
    require(type(samples) is list and len(samples)==16 and bool(context),'predeclared sixteen calibration attempts')
    records=[];short=[];previous=None
    for s in samples:
        require(type(s) is Sample and s.context==context,'worker context changed')
        # Existing 1s JS callback waiting bound. A wide sample is never an
        # authority or used to tighten the <=20ms precision bound.
        lo,hi=s.full_bounds(1_000_000)
        if previous:
            require(s.before>previous.after and s.web_perf>previous.web_perf and s.web_wall>=previous.web_wall,'calibration order')
            dt=s.before-previous.before
            require(abs((s.wall_before-previous.wall_before)*1000-dt)<=10000,'raw calibration continuity')
        records.append((s,lo,hi))
        if s.after-s.before<=MAX_CALIBRATION_US:short.append((s,lo,hi))
        previous=s
    require(len(short)>=3,'insufficient short actual callbacks')
    final=samples[-1];intervals=[]
    for s,a,b in records:
        d=final.web_perf-s.web_perf
        require(0<=d<=MAX_AGE_US,'calibration set expired')
        intervals.append((a-pad(d),b+pad(d)))
    require(max(l for l,h in intervals)<=min(h for l,h in intervals),'all callback brackets contradict')
    latest,lo,hi=short[-1]
    return Mapping(context,latest,lo,hi)

def actual_worker_elapsed(mapping,context,perf,worker_wall,before,after,wall_before,wall_after):
    require(type(mapping) is Mapping and mapping.context==context and integer(perf) and epoch(worker_wall),'worker context or timestamp')
    bounded_native(before,after,wall_before,wall_after,HANDOFF_US)
    d=perf-mapping.anchor.web_perf
    require(0<=d<=MAX_AGE_US and before>=mapping.anchor.after,'calibration future/stale')
    require(wall_before<=worker_wall<=wall_after and
            abs((wall_before-mapping.anchor.wall_before)*1000-(before-mapping.anchor.before))<=10000,'raw web wall/native continuity')
    # Actual worker callback necessarily happened after native send and
    # before native response. Intersect actual causal bracket (NOT a claim
    # of UTC accuracy) with independent conservative relative mapping.
    low=max(before,perf+mapping.low-pad(d)-QUANTIZATION_US)
    high=min(after,perf+mapping.high+pad(d)+QUANTIZATION_US)
    require(low<=high,'worker elapsed contradiction')
    return low,high

def observed_utc(fixed_low_ms,fixed_high_ms,origin_elapsed_us,cutoff_elapsed_us,cutoff_raw_wall,worker_raw_wall,elapsed_interval):
    require(epoch(fixed_low_ms) and epoch(fixed_high_ms) and 0<=fixed_high_ms-fixed_low_ms<=300 and integer(origin_elapsed_us) and epoch(cutoff_raw_wall) and epoch(worker_raw_wall),'fixed reference scope')
    lo,hi=elapsed_interval
    require(origin_elapsed_us<=cutoff_elapsed_us<=lo<=hi<=cutoff_elapsed_us+HANDOFF_US and 0<=worker_raw_wall-cutoff_raw_wall<=2000,'original 2s native worker handoff')
    # Outward exact integer millisecond rounding. Reference proof at both
    # earliest/latest native coordinates remains mandatory independently.
    return fixed_low_ms+(lo-origin_elapsed_us)//1000,fixed_high_ms+(hi-origin_elapsed_us+999)//1000

def two_phase_elapsed(first,second,raw_first,raw_second):
    f0,f1=first;s0,s1=second
    require(f0<=f1<=s0<=s1 and s1-f0<=PHASE_US and 0<=raw_second-raw_first<=8000,'original 8s two-phase window')
    return True

def prior_worker_elapsed(mapping,context,perf,worker_wall,before,wall_before):
    """Forward-only worker bound: the actual native dispatch coordinate is
    known, but the later callback has not happened. Never use later callback
    to narrow the observed interval supplied to the two original engines."""
    require(type(mapping) is Mapping and mapping.context==context and integer(perf) and
            epoch(worker_wall) and integer(before) and epoch(wall_before),'worker context or timestamp')
    d=perf-mapping.anchor.web_perf
    require(0<=d<=MAX_AGE_US and before>=mapping.anchor.after and
            wall_before<=worker_wall and worker_wall-wall_before<=2000 and
            abs((wall_before-mapping.anchor.wall_before)*1000-(before-mapping.anchor.before))<=10000,
            'prior calibration expired or raw continuity')
    lo=max(before,perf+mapping.low-pad(d)-QUANTIZATION_US)
    hi=perf+mapping.high+pad(d)+QUANTIZATION_US
    require(lo<=hi<=before+HANDOFF_US,'prior mapped worker handoff')
    return lo,hi

def verify_worker_callback(mapping,context,perf,worker_wall,before,after,wall_before,wall_after,prior):
    """Reproduce the exact original prior bound + require the actual causal
    callback to corroborate it. The narrower intersection is NEVER returned
    for decision use. Native wall and monotonic bounds stay mandatory."""
    require(tuple(prior)==prior_worker_elapsed(mapping,context,perf,worker_wall,before,wall_before),
            'worker prior interval changed')
    actual_worker_elapsed(mapping,context,perf,worker_wall,before,after,wall_before,wall_after)
    return True
