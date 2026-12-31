"""Replay immutable public receipts from exact new app-module isolated test.
No cryptographic reauthentication, real market eligibility, or strategy."""
import json, sys
from pathlib import Path
from interval_study import require, integer, drift
from series_replay import replay_series
from receipt_replay import replay
from projection_study import Point, Receipt, build_hull

MARKER='NTS_STREAM_CANCELED attempts=5 samples=5 ready=false publish=false'

def stream_replay(text):
    require(text.splitlines().count(MARKER)==1 and 'NTS_STREAM_REFUSED' not in text,'owner cancellation terminal evidence missing')
    def rows(tag):
        return [json.loads(l[len(tag)+1:]) for l in text.splitlines() if l.startswith(tag+' ')]
    raw=rows('NTS_STREAM_RAW')
    series=replay_series('\n'.join(json.dumps(r) for r in raw),'android',declared_count=9)
    samples=[r for r in raw if r.get('kind')=='authenticated_sample']
    clocks=rows('NTS_STREAM_OS');pts=rows('NTS_STREAM_POINT');h=rows('NTS_STREAM_HULL')
    require(len(samples)==len(clocks)==5 and len(pts)>=2 and len(h)==1,'stream brackets missing')
    network=clocks[0]['network'];generation=raw[0]['generation'];prior=None;receipts=[]
    require(type(network) is str and bool(network) and len(network)<=128,'network identity')
    for r,c in zip(samples,clocks):
        require(r['conditional_valid'] is True and c['generation']==generation and c['uid']==r['uid_sha256'] and c['network']==network,'sample provenance')
        w=r['w1_ns']//1000000;m=r['boot1_ns']//1000000
        q=replay(r);lo=q['low_epoch_ms']-1;hi=q['high_epoch_ms']+1
        a,b,u,v,t=(c[k] for k in ('osElapsed','observedElapsed','osWall','observedWall','osTime'))
        require(all(integer(x) for x in (a,b,u,v,t)) and 0<=b-m<=2000 and abs(a-m)<=2000 and b>=a and abs((v-w)-(b-m))<=10 and abs((u-w)-(a-m))<=10,'Java/Go delivery clock continuity')
        d=a-m;pad=drift(abs(d))
        require(lo+d-pad-250<=t<=hi+d+pad+250,'OS reject-only conflict')
        if prior:
            require(m-prior[0]>=16000 and abs((t-prior[1])-(a-prior[2]))<=20 and abs((w-prior[3])-(m-prior[0]))<=10,'Java renewal continuity')
        prior=(m,t,a,w)
        receipts.append(Receipt(generation,r['uid_sha256'],m,w,lo,hi,b,v))
    points=[Point(p['wall'],p['elapsed']) for p in pts]
    require(points[0].elapsed>=clocks[2]['observedElapsed'] and points[-1].elapsed<=clocks[-1]['observedElapsed']+2000,'no retrospective anchors')
    bound=build_hull(points,receipts,generation);expected={'origin':bound.start_elapsed,'low':bound.low,'high':bound.high,'width':bound.high-bound.low}
    require(h[0]==expected,'native/replay hull contradiction')
    return dict(stream_cancellation_verified=True,app_module_clock_only=True,os_network_reject_only=True,points=len(points),hull=expected,**series)

if __name__=='__main__': print(json.dumps(stream_replay(Path(sys.argv[1]).read_text()),indent=2))
