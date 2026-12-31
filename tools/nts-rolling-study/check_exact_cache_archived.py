"""Exact actual archived Android first admission + first step. The prepare
coordinates below are a hypothetical offline observation near the recorded
native dispatch because the real prepare timed out and gave no Worker clock.
This is performance / full original state equality only, not online proof."""
import json,pathlib,time,hashlib,sys
from rolling_worker_protocol import RollingWorkerStudy
from dual_continuous_study import ObservedInterval

def result(root):
    root=pathlib.Path(root);raw=(root/'nts-rolling.jsonl').read_text()
    records=[json.loads(x) for x in raw.splitlines()]
    calls={r.get('id'):r for r in records}
    p0=(root/'nts-prefix.json').read_text();p1=(root/'nts-full.json').read_text()
    metrics={}
    states=[]
    for label,cache in [('cold',False),('exact_warm',True)]:
        s=RollingWorkerStudy(exact_closed_cache=cache)
        start=time.perf_counter()
        assert s.initial(json.loads(p0))['prefix_ok']
        initial=s.initial(json.loads(p1))
        assert initial['conditional_initial']
        metrics[label]={'initial_ms':(time.perf_counter()-start)*1000}
        s.calibrate(json.loads(calls[20]['raw']),calls[4]['result']['context'])
        r=calls[21];d=json.loads(r['raw'])
        step=s.evaluate('step',d['serial'],d['data'],r['result']['web'])
        expected={k:v for k,v in r['result'].items() if k not in ('web','sha256')}
        assert step==expected,(label,step,expected)
        cb=json.loads(calls[22]['raw'])
        assert s.callback(cb['serial'],cb['after'],cb['wall_after'])['callback_verified']
        # Native dispatch point is actual but hypothetical worker interval:
        # never count this as real completed prepare or strategy.
        observed=ObservedInterval(calls[23]['wall_before']+2,calls[23]['before_us']//1000+2,calls[23]['before_us']//1000+4)
        start=time.perf_counter();pr=s.dual.prepare(observed,s.refs)
        metrics[label].update(prepare_ms=(time.perf_counter()-start)*1000,receipt=pr)
        states.append([w.prepared for w in s.dual.workers])
        assert pr['conditional_prepared']
    assert states[0]==states[1], 'original cold vs warm complete prepared state must agree exactly'
    assert metrics['exact_warm']['receipt']['exact_cache_metrics']==[dict(hits=8,rebuilds=0,appends=0,errors=0)]*2
    return dict(scope='actual immutable Android prefix/full/first-step + hypothetical offline prepare coordinate; exact original cold vs warm full states equal; no online prepare/strategy',
        raw_audit_sha256=hashlib.sha256(raw.encode()).hexdigest(),original_prepared_states_equal=True,metrics=metrics,ready=False,publish=False)
if __name__=='__main__':print(json.dumps(result(sys.argv[1]),ensure_ascii=False,indent=2))
