"""Nonpublishing replay of sanitized library-authenticated NTPv4 receipt.

The public 48-byte header and a hash of the UID are NOT sufficient to
re-authenticate the packet; the NTS library validation was performed live.
This checks internal consistency and conditional bounds without access to
cookie/key material. It never grants a trusted clock or market eligibility.
"""
import json
from pathlib import Path
from interval_study import GUARD, MAX_WIDTH, require, integer

NS=1_000_000_000
NTP_UNIX=2208988800


def stamp(raw):
    n=int.from_bytes(raw,'big');sec=n>>32;fraction=n&0xffffffff
    require(sec>=NTP_UNIX,'unsupported NTP era (research era 0 only)')
    return (sec-NTP_UNIX)*NS+(fraction*NS>>32)


def fixed_ms_ns(raw,signed=False):
    v=int.from_bytes(raw,'big',signed=signed)
    return v*NS//65536


def replay(row):
    require(row.get('kind')=='authenticated_sample' and row.get('authenticated') is True and
            row.get('source')=='time.cloudflare.com','missing live auth receipt')
    require(all(row.get(k) is False for k in ('ready','publish','utc_authority_established')),'nonpublishing flags')
    raw=bytes.fromhex(row['public_header_hex']); require(len(raw)==48,'NTP header size')
    require(raw[0]>>6==0 and (raw[0]>>3)&7==4 and raw[0]&7==4 and 1<=raw[1]<=15,'NTP header type')
    require(raw[1]==row['stratum'] and row['leap']==0,'NTP stratum/leap mismatch')
    for name,part in [('reference_ns',raw[16:24]),('t2_ns',raw[32:40]),('t3_ns',raw[40:48])]:
        require(integer(row[name]) and abs(row[name]-stamp(part))<=1,name+' mismatch')
    for name,part,signed in [('root_delay_ns',raw[4:8],True),('root_dispersion_ns',raw[8:12],False)]:
        require(integer(row[name]) and abs(row[name]-fixed_ms_ns(part,signed))<=1,name+' mismatch')
    precision=int.from_bytes(raw[3:4],'big',signed=True)
    require(-40<=precision<=0 and integer(row['precision_ns']) and abs(row['precision_ns']-int(NS*(2.0**precision)))<=1,'precision mismatch')
    uid=row['uid_sha256'];require(type(uid) is str and len(uid)==64 and all(c in '0123456789abcdef' for c in uid),'UID hash')
    m0,m1,w0,w1,t1,t2,t3,t4,rd,dp,pr=(row[k] for k in ('m0_ns','m1_ns','w0_ns','w1_ns','t1_ns','t2_ns','t3_ns','t4_ns','root_delay_ns','root_dispersion_ns','precision_ns'))
    require(all(integer(x) for x in (m0,m1,w0,w1,t1,t2,t3,t4,rd,dp,pr)),'integer coordinates')
    delta=m1-m0
    require(0<delta<=300_000_000 and abs((w1-w0)-delta)<=5_000_000,'slow/discontinuous sample')
    require(w0<=t1<=t4<=w1 and t2<=t3 and row['reference_ns']<=t2 and t3-t2<=delta+1000,'timestamp order')
    require(integer(row['round_trip_ns']) and abs(row['round_trip_ns']-max(0,t4-t1-(t3-t2)))<=2,'library RTT mismatch')
    require(0<=rd<=300_000_000 and 0<=dp<=300_000_000 and 0<=pr<=300_000_000,'uncertainty')
    # outward integer bound; no assumption of symmetric network path.
    # Root distance + 27ms and 100ppm remain explicit research assumptions.
    root=(rd+1)//2+dp+pr+GUARD*1_000_000
    pad=(delta*100+999999)//1000000+1_000_000
    low=(t3-root-pad)//1_000_000
    high=(t2+delta+root+pad+999999)//1_000_000
    require(low<=high and high-low<=MAX_WIDTH and w1//1_000_000-5000<=low<=high<=w1//1_000_000+5000,'conditional interval rejected')
    return {'conditional_consistency':True,'source':row['source'],'anchor_elapsed_ns':m1,
            'low_epoch_ms':low,'high_epoch_ms':high,'width_ms':high-low,
            'outer_duration_ns':delta,'reported_rtt_ns':row['round_trip_ns'],
            'live_library_auth_reported':True,'independent_cryptographic_reauthentication':False,
            'utc_authority_established':False,'ready':False,'publish':False}

def replay_stream(text, platform):
    rows=[json.loads(x) for x in text.splitlines() if x.strip()]
    require(len(rows)==3 and all(type(x) is dict for x in rows),'single complete acquisition stream required')
    start,tls,row=rows
    require(start['kind']=='start' and start['os']==platform and start['host']=='time.cloudflare.com' and
            start['ready'] is False and start['publish'] is False,'start platform/scope')
    require(tls.get('kind')=='tls' and tls.get('server')=='time.cloudflare.com:4460' and tls.get('verified') is True
            and tls.get('alpn')=='ntske/1','TLS evidence mismatch')
    require(tls.get('dial_target')==('162.159.200.1:4460' if platform=='android' else 'time.cloudflare.com:4460'),'predeclared transport mismatch')
    digest=tls['cert_sha256'];require(type(digest) is str and len(digest)==64 and all(c in '0123456789abcdef' for c in digest),'TLS certificate hash')
    require(row['ntp_destination'] in ('time.cloudflare.com:123','162.159.200.1:123','162.159.200.123:123','[2606:4700:f1::1]:123','[2606:4700:f1::123]:123'),'unapproved NTP destination')
    return {'platform':platform,**replay(row)}

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('path');parser.add_argument('--platform',choices=['linux','android']);a=parser.parse_args()
    raw=Path(a.path).read_text()
    print(json.dumps(replay_stream(raw,a.platform) if a.platform else replay(json.loads(raw)),indent=2))
