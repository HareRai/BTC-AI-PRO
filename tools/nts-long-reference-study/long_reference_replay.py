"""Bounded 365-sample Linux NTS SOURCE study. No market or strategy.
Native live library cryptographic authentication is reported; sanitized
receipts independently verify arithmetic and lineage only.
"""
import json,pathlib,sys
from receipt_replay import replay
from interval_study import require,integer,MAX_AGE,MAX_WIDTH
from projection_study import Receipt

COUNT=365

def long_reference_replay(text):
    rows=[json.loads(l) for l in text.splitlines() if l.strip()]
    require(len(rows)==2+2*COUNT,'complete predeclared long acquisition required')
    head,tls=rows[:2];g=head.get('generation')
    require(head.get('kind')=='start' and head.get('os')=='linux' and head.get('count')==COUNT and head.get('host')=='time.cloudflare.com' and head.get('ready') is False and head.get('publish') is False and isinstance(g,str) and len(g)==32 and all(c in '0123456789abcdef' for c in g),'source scope')
    cert=tls.get('cert_sha256')
    require(tls.get('kind')=='tls' and tls.get('server')==tls.get('dial_target')=='time.cloudflare.com:4460' and tls.get('verified') is True and tls.get('alpn')=='ntske/1' and isinstance(cert,str) and len(cert)==64 and all(c in '0123456789abcdef' for c in cert),'source TLS evidence')
    previous=None;refs=[];seen=set();destination=None;maxwidth=0;prior=None
    base=None;total_low=total_high=None;max_gap=0
    for i in range(COUNT):
        a,r=rows[2+i*2:4+i*2]
        require(a.get('kind')=='attempt' and r.get('kind')=='authenticated_sample' and a.get('index')==r.get('index')==i and a.get('generation')==r.get('generation')==g and r.get('conditional_valid') is True,'attempt/sample identity')
        require(all(a[k]==r[k] for k in ('m0_ns','w0_ns','boot0_ns')),'attempt coordinates')
        require(r['ntp_destination'] in ('time.cloudflare.com:123','162.159.200.1:123','162.159.200.123:123','[2606:4700:f1::1]:123','[2606:4700:f1::123]:123'),'destination allowed')
        if destination is None:destination=r['ntp_destination']
        require(r['ntp_destination']==destination,'destination changed')
        for k in ('boot0_ns','boot1_ns','poll_ns'):require(integer(r[k]) and r[k]>=0,'source clock coordinate')
        require(abs((r['boot1_ns']-r['boot0_ns'])-(r['m1_ns']-r['m0_ns']))<=5_000_000,'source suspend')
        if previous:
            dt=r['m0_ns']-previous['m0_ns']
            require(r['m0_ns']-previous['m1_ns']>=max(20_000_000_000,previous['poll_ns']) and previous['poll_ns']<=20_000_000_000,'predeclared polling cadence')
            require(abs((r['boot0_ns']-previous['boot0_ns'])-dt)<=5_000_000 and abs((r['w0_ns']-previous['w0_ns'])-dt)<=10_000_000,'raw native continuity')
        previous=r
        q=replay(r);uid=r['uid_sha256'];require(uid not in seen,'source UID replay');seen.add(uid)
        ref=Receipt(g,uid,r['boot1_ns']//1000000,r['w1_ns']//1000000,q['low_epoch_ms']-1,q['high_epoch_ms']+1)
        require(ref.high-ref.low<=MAX_WIDTH and ref.wall-5000<=ref.low<=ref.high<=ref.wall+5000,'source conditional bounds')
        maxwidth=max(maxwidth,ref.high-ref.low)
        if prior:
            gap=ref.elapsed-prior.elapsed;max_gap=max(max_gap,gap)
            require(20000<=gap<=MAX_AGE and abs((ref.wall-prior.wall)-gap)<=10,'native renewal/continuity')
            old=prior.at(ref.elapsed);require(max(old[0],ref.low)<=min(old[1],ref.high),'renewal contradicts')
        refs.append(ref)
        available=[p for p in refs if 0<=ref.elapsed-p.elapsed<=MAX_AGE]
        intervals=[p.at(ref.elapsed) for p in available]
        require(max(l for l,h in intervals)<=min(h for l,h in intervals),'prior references conflict')
        if i>=2:require(len(available)>=3,'insufficient group at renewal')
        if i==2:
            base=ref;total_low,total_high=ref.low,ref.high
        elif i>2:
            # Enclose every integer millisecond using the old reference up to
            # the new prior anchor and new own wider interval after renewal.
            # Endpoint extrema suffice: projection drift grows monotonically
            # with elapsed, after normalizing to the same origin.
            assert base is not None and prior is not None
            for anchor,at in ((prior,prior.elapsed),(prior,ref.elapsed-1),(ref,ref.elapsed)):
                lo,hi=anchor.at(at);off=at-base.elapsed
                total_low=min(total_low,lo-off);total_high=max(total_high,hi-off)
        prior=ref
    require(base is not None and refs[-1].elapsed-base.elapsed>=7200000,'less than 120 minutes after three-sample certification')
    options=[]
    for margin in (0,5,10,20,40,80,100):
        lo,hi=base.low-margin,base.high+margin
        options.append({'predeclared_symmetric_margin_ms':margin,'width_ms':hi-lo,'within_reference_cap':hi-lo<=MAX_WIDTH,
            'all_actual_clock_only_bounds_enclosed':hi-lo<=MAX_WIDTH and lo<=total_low<=total_high<=hi})
    return {'scope':'actual Linux time-only source study, nonpublishing; no Android OS comparator, no market',
            'authenticated_samples':len(refs),'native_attempts':COUNT,'actual_certified_duration_ms':refs[-1].elapsed-base.elapsed,
            'maximum_renewal_gap_ms':max_gap,'max_single_bound_width_ms':maxwidth,
            'fixed_origin_first_width_ms':base.high-base.low,'total_actual_required_hull_width_ms':total_high-total_low,
            'total_extent_relative_to_first':[total_low-base.low,total_high-base.high],'fixed_margin_options':options,
            'conditional_source_120m_consistent':True,'actual_android_runtime_120m_proven':False,
            'ready':False,'publish':False,'utc_authority_established':False,'independent_cryptographic_reauthentication':False}
if __name__=='__main__':print(json.dumps(long_reference_replay(pathlib.Path(sys.argv[1]).read_text()),indent=2))
