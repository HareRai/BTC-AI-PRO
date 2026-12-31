import pathlib,sys,json
from interval_study import require,integer
from web_monotonic_mapping_study import Sample,calibrate_many,actual_worker_elapsed

def replay(text):
    require('CLOCK_MAP_COMPLETE samples=38 no_market=true ready=false publish=false' in text and 'CLOCK_MAP_REFUSED' not in text,'complete actual page and worker observations required')
    rows=[json.loads(l.split('CLOCK_MAP_RAW ',1)[1]) for l in text.splitlines() if 'CLOCK_MAP_RAW ' in l]
    require(len(rows)==38,'exact actual sample count')
    out={};contexts=set()
    for kind,base in (('page',0),('worker',40)):
        first=[x for x in rows if x.get('kind')==kind and x.get('phase')=='calibrate']
        second=[x for x in rows if x.get('kind')==kind and x.get('phase')=='observe']
        require([r['id'] for r in first]==list(range(base,base+16)) and [r['id'] for r in second]==list(range(base+100,base+103)),'predetermined sequence')
        def validate(r):
            x=r['web']
            require(r['status']=='measured' and x['phase']=='probe' and x['id']==r['id'] and integer(x['performance_us']),'actual callback identity')
            return x
        xs=[validate(r) for r in first]
        c=xs[0]['context'];require(c not in contexts,'page and worker must have distinct context');contexts.add(c)
        samples=[Sample(x['context'],r['before_us'],r['after_us'],r['wall_before'],r['wall_after'],x['performance_us'],x['wall']) for r,x in zip(first,xs)]
        m=calibrate_many(samples,c);widths=[]
        for r in second:
            x=validate(r)
            lo,hi=actual_worker_elapsed(m,x['context'],x['performance_us'],x['wall'],r['before_us'],r['after_us'],r['wall_before'],r['wall_after'])
            widths.append(hi-lo)
        out[kind]={'actual_calibration_roundtrip_us':[r['after_us']-r['before_us'] for r in first],
                   'short_calibration_count':sum(r['after_us']-r['before_us']<=20000 for r in first),
                   'all_wide_brackets_reject_only':True,'actual_observed_elapsed_width_us':widths,'conditional_mapping_consistent':True}
    return {'scope':'actual local Android WebView page and separate worker relative mapping only','views':out,'actual_market':False,'ready':False,'publish':False}
if __name__=='__main__':print(json.dumps(replay(pathlib.Path(sys.argv[1]).read_text()),indent=2))
