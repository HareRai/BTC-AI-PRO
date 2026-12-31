"""Replay immutable public receipts from exact new app-module isolated test.
No cryptographic reauthentication, real market eligibility, or strategy."""
import json, sys
from pathlib import Path
from interval_study import require, integer, drift
from series_replay import replay_series
from receipt_replay import replay
from projection_study import Point, build_hull
from native_capture_replay import evidence

MARKER='NTS_STREAM_CANCELED attempts=5 samples=5 ready=false publish=false'

def stream_replay(text,*,require_bracket=True):
    require(text.splitlines().count(MARKER)==1 and 'NTS_STREAM_REFUSED' not in text,'owner cancellation terminal evidence missing')
    def rows(tag):
        return [json.loads(l[len(tag)+1:]) for l in text.splitlines() if l.startswith(tag+' ')]
    raw=rows('NTS_STREAM_RAW')
    series=replay_series('\n'.join(json.dumps(r) for r in raw),'android',declared_count=9)
    samples=[r for r in raw if r.get('kind')=='authenticated_sample']
    clocks=rows('NTS_STREAM_OS');pts=rows('NTS_STREAM_POINT');h=rows('NTS_STREAM_HULL')
    require(len(samples)==len(clocks)==5 and len(pts)>=2 and len(h)==1,'stream brackets missing')
    generation,network,receipts=evidence(raw,clocks,require_bracket=require_bracket)
    points=[Point(p['wall'],p['elapsed']) for p in pts]
    require(points[0].elapsed>=clocks[2]['observedElapsed'] and points[-1].elapsed<=clocks[-1]['observedElapsed']+2000,'no retrospective anchors')
    bound=build_hull(points,receipts,generation);expected={'origin':bound.start_elapsed,'low':bound.low,'high':bound.high,'width':bound.high-bound.low}
    require(h[0]==expected,'native/replay hull contradiction')
    return dict(stream_cancellation_verified=True,app_module_clock_only=True,os_network_reject_only=True,points=len(points),hull=expected,**series)

if __name__=='__main__': print(json.dumps(stream_replay(Path(sys.argv[1]).read_text()),indent=2))
