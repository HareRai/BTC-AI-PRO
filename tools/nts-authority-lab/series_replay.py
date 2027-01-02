"""Independent conditional replay for a bounded five-query NTS lab only.
No runtime, no market, no UTC authority. All attempts must be retained and
accepted, no dropping a slow/conflicting sample or reusing stale samples.
"""
import json, sys
from pathlib import Path
from interval_study import require, integer
from receipt_replay import replay
from renewal_study import study, Snapshot


def replay_series(raw,platform,expected_count=5,*,declared_count=None):
    rows=[json.loads(x) for x in raw.splitlines() if x.strip()]
    require(expected_count in (5,9) and len(rows)==2+expected_count*2,'complete fixed acquisition stream required')
    require(declared_count is None or (platform,expected_count,declared_count)==('android',5,9),'unsupported explicitly canceled stream')
    head,tls=rows[:2];g=head.get('generation');require(head.get('kind')=='start' and head.get('os')==platform and head.get('count')==(expected_count if declared_count is None else declared_count) and head.get('host')=='time.cloudflare.com' and type(g) is str and len(g)==32 and head.get('ready') is False and head.get('publish') is False,'series start')
    require(tls.get('kind')=='tls' and tls.get('server')=='time.cloudflare.com:4460' and tls.get('verified') is True and tls.get('alpn')=='ntske/1' and tls.get('dial_target')==('162.159.200.1:4460' if platform=='android' else 'time.cloudflare.com:4460'),'TLS evidence')
    require(type(tls.get('cert_sha256')) is str and len(tls['cert_sha256'])==64,'TLS certificate digest')
    snapshots=[];previous=None;dest=None
    for i in range(expected_count):
        a,r=rows[2+i*2:4+i*2]
        require(a.get('kind')=='attempt' and a.get('index')==i and r.get('index')==i and a.get('generation')==r.get('generation')==g,'attempt lineage')
        require(all(a[k]==r[k] for k in ('m0_ns','w0_ns','boot0_ns')),'attempt coordinate mismatch')
        require(r['ntp_destination'] in ('time.cloudflare.com:123','162.159.200.1:123','162.159.200.123:123','[2606:4700:f1::1]:123','[2606:4700:f1::123]:123'),'destination')
        if dest is None:dest=r['ntp_destination']
        require(dest==r['ntp_destination'],'destination changed')
        out=replay(r)
        for key in ('boot0_ns','boot1_ns','poll_ns'):
            require(integer(r[key]) and r[key]>=0,'boot/poll coordinate')
        require(abs((r['boot1_ns']-r['boot0_ns'])-(r['m1_ns']-r['m0_ns']))<=5_000_000,'suspend/discontinuity')
        if previous:
            delta=r['m0_ns']-previous['m0_ns']
            require(r['m0_ns']-previous['m1_ns']>=max(16_000_000_000,previous['poll_ns']) and previous['poll_ns']<=20_000_000_000,'poll cadence')
            require(abs((r['boot0_ns']-previous['boot0_ns'])-delta)<=5_000_000 and abs((r['w0_ns']-previous['w0_ns'])-delta)<=10_000_000,'suspend/wall discontinuity')
        previous=r
        # floor the relative anchor to integer ms and expand by one ms to
        # preserve the nanosecond boundary rather than pretending exactness.
        snapshots.append(Snapshot(g,r['uid_sha256'],r['m0_ns']//1_000_000,r['m1_ns']//1_000_000,out['low_epoch_ms']-1,out['high_epoch_ms']+1))
    return {'platform':platform,**study(snapshots,g,expected_count=expected_count),'independent_cryptographic_reauthentication':False}

if __name__=='__main__':print(json.dumps(replay_series(Path(sys.argv[1]).read_text(),sys.argv[2]),indent=2))
