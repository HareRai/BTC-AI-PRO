"""Conditional observation-only replay of native private acquisition proof.
The Go NTS library performed actual cryptographic verification inside the
app process. These sanitized rows cannot independently authenticate a packet.
Never accept caller-supplied proofs as authorized market/strategy inputs.
No network, risk evaluation, time adjustment, readiness, or publication.
"""
import json
from interval_study import require,integer,epoch,mono,drift
from receipt_replay import replay
from projection_study import Receipt,Point,build_hull
from market_projection_study import prefix,assess,raw_points

def evidence(rows,clocks,*,require_bracket=False):
    require(type(rows) is list and type(clocks) is list and 3<=len(clocks)<=9 and len(rows)==2+len(clocks)*2,'exact completed reference pairs')
    require(all(type(r) is dict for r in rows+clocks),'reference record shape')
    head,tls=rows[:2];generation=head.get('generation')
    require(head.get('kind')=='start' and head.get('os')=='android' and head.get('count')==9 and head.get('host')=='time.cloudflare.com' and head.get('ready') is False and head.get('publish') is False and type(generation) is str and len(generation)==32 and all(c in '0123456789abcdef' for c in generation),'reference session scope')
    cert=tls.get('cert_sha256')
    require(tls.get('kind')=='tls' and tls.get('verified') is True and tls.get('server')=='time.cloudflare.com:4460' and tls.get('dial_target')=='162.159.200.1:4460' and tls.get('alpn')=='ntske/1' and type(cert) is str and len(cert)==64 and all(c in '0123456789abcdef' for c in cert),'reference TLS provenance')
    network=clocks[0].get('network');require(type(network) is str and 0<len(network)<=128,'network identity')
    previous=None;previous_os=None;receipts=[];seen=set();dest=None
    for i,c in enumerate(clocks):
        a,r=rows[2+i*2:4+i*2];uid=r.get('uid_sha256')
        require(a.get('kind')=='attempt' and r.get('kind')=='authenticated_sample' and a.get('index')==r.get('index')==i and a.get('generation')==r.get('generation')==generation and r.get('conditional_valid') is True,'actual native lineage')
        require(all(a[k]==r[k] for k in ('m0_ns','w0_ns','boot0_ns')),'attempt mismatch')
        keys={'generation','uid','osTime','osElapsed','osWall','observedWall','observedElapsed','network'}
        bracket={'osEndElapsed','osEndWall'}
        require((set(c)==keys|bracket or not require_bracket and set(c)==keys) and c['generation']==generation and c['uid']==uid and c['network']==network,'actual Java delivery lineage')
        require(uid not in seen,'duplicate reference');seen.add(uid)
        require(r['ntp_destination'] in ('time.cloudflare.com:123','162.159.200.1:123','162.159.200.123:123','[2606:4700:f1::1]:123','[2606:4700:f1::123]:123'),'reference destination')
        if dest is None:dest=r['ntp_destination']
        require(dest==r['ntp_destination'],'reference destination changed')
        for k in ('boot0_ns','boot1_ns','poll_ns'):require(integer(r[k]) and r[k]>=0,'reference clock coordinate')
        d=r['m1_ns']-r['m0_ns']
        require(abs((r['boot1_ns']-r['boot0_ns'])-d)<=5_000_000,'reference suspend')
        if previous:
            delta=r['m0_ns']-previous['m0_ns']
            require(r['m0_ns']-previous['m1_ns']>=max(16_000_000_000,previous['poll_ns']) and previous['poll_ns']<=20_000_000_000 and abs((r['boot0_ns']-previous['boot0_ns'])-delta)<=5_000_000 and abs((r['w0_ns']-previous['w0_ns'])-delta)<=10_000_000,'reference native pacing/continuity')
        previous=r
        q=replay(r);m=r['boot1_ns']//1000000;w=r['w1_ns']//1000000
        lo=q['low_epoch_ms']-1;hi=q['high_epoch_ms']+1
        a,b,u,v,t=(c[k] for k in ('osElapsed','observedElapsed','osWall','observedWall','osTime'))
        ae=c.get('osEndElapsed',a);ue=c.get('osEndWall',u)
        require(mono(a) and mono(b) and mono(ae) and epoch(u) and epoch(v) and epoch(t) and epoch(ue) and
                0<=a-m<=b-m<=2000 and a<=ae<=b and 0<=ae-a<=20 and u<=ue<=v and
                abs((ue-u)-(ae-a))<=5 and abs((v-w)-(b-m))<=10 and
                abs((u-w)-(a-m))<=10 and abs((ue-w)-(ae-m))<=10,'Java/Go delivery clock continuity or OS bracket')
        d0=a-m;d1=ae-m;p0=drift(d0);p1=drift(d1)
        require(max(lo+d0-p0,lo+d1-p1)-250<=t<=min(hi+d0+p0,hi+d1+p1)+250,'OS reject-only disagreement')
        if previous_os:
            pm,pt,pa,pw=previous_os
            require(m-pm>=16000 and abs((t-pt)-(a-pa))<=20 and abs((w-pw)-(m-pm))<=10,'Java renewal continuity')
        previous_os=m,t,a,w
        receipts.append(Receipt(generation,uid,m,w,lo,hi,b,v))
    return generation,network,receipts

def native_replay(packet,periods,proof,*,full,allow_legacy=False):
    out={'prefix_ok':False,'conditional_both_endpoints_accept':False,'ready':False,'publish':False,'utc_authority_established':False}
    try:
        require(type(proof) is dict and set(proof)=={'kind','marketSession','generation','network','capturedWall','capturedElapsed','samples','attemptPending','rows','os','hull','ready','publish'},'native proof shape')
        require((proof['kind']=='native-nts-capture-research-v2' or allow_legacy and proof['kind']=='native-nts-capture-research-v1') and integer(proof['marketSession']) and proof['marketSession']==packet['session'] and proof['marketSession']>0 and proof['ready'] is False and proof['publish'] is False and type(proof['attemptPending']) is bool,'native proof scope')
        require(integer(proof['samples']) and proof['samples']==len(proof['os']),'native reference count')
        generation,network,refs=evidence(proof['rows'],proof['os'],require_bracket=proof['kind']=='native-nts-capture-research-v2')
        require(generation==proof['generation'] and network==proof['network'],'native proof identity')
        w,m=packet['wall'],packet['elapsed'];cw,cm=proof['capturedWall'],proof['capturedElapsed']
        require(epoch(cw) and mono(cm) and 0<=cm-m<=(15000 if full else 6000) and 0<=cw-w<=(15000 if full else 6000) and abs((cw-w)-(cm-m))<=10,'native proof delivery bound')
        require(cm>=refs[-1].delivered and cw>=refs[-1].delivered_wall,'proof before sample delivery')
        # The still-current reference at proof creation must also be valid.
        build_hull([Point(cw,cm)],refs,generation)
        if full:
            points=raw_points(packet,periods)
        else:
            require(periods is None and packet.get('riskInputs') in ({},None),'prefix contains REST')
            points=[Point(packet['startWall'],packet['startElapsed']),Point(w,m)]
            points.extend(Point(f['wall'],f['elapsed']) for f in packet['frames'])
            points.sort(key=lambda p:(p.elapsed,p.wall))
        h=build_hull(points,refs,generation)
        require(proof['hull']=={'origin':h.start_elapsed,'low':h.low,'high':h.high},'native independent hull mismatch')
        exact=assess(packet,periods,refs,generation) if full else prefix(packet,refs,generation)
        require(exact.get('ready') is False and exact.get('publish') is False,'prohibited market publication')
        out.update(exact)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError) as e:out['reason']=str(e)[:180]
    return out
