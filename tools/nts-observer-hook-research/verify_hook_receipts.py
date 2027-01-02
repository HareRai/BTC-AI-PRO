import json,re,sys
from pathlib import Path
d=Path(sys.argv[1]);out={}
for name,discard in (('ordinary',False),('discard',True)):
    text=(d/f'observer-{name}.txt').read_text()
    m=re.findall(r'NTS_PACKED_OBSERVER_INSTALL initial=(\w+) read_only_probes=(\d+) missing=(\d+) confirmed=true owner=true synthetic_discard=(true|false)',text)
    assert len(m)==1,(name,m)
    initial,probes,missing,kind=m[0];assert kind==str(discard).lower() and int(probes)>=1 and int(missing)<int(probes)
    assert initial in ('true','no_callback')
    if discard:assert initial=='no_callback'
    rows=[json.loads(x) for x in (d/f'nts-hook-{name}.jsonl').read_text().splitlines()]
    assert len(rows)==1 and rows[0]['id']==1 and rows[0]['mode']=='warm' and rows[0]['raw']=='' 
    assert rows[0]['result']=={'warm':True,'ready':False,'publish':False} and rows[0]['after_us']>=rows[0]['before_us']
    out[name]={'actual_warm':True,'synthetic_discard':discard,'initial':initial,'probes':int(probes),'missing':int(missing),'warm_elapsed_ms':(rows[0]['after_us']-rows[0]['before_us'])/1000}
(d/'independent-hook-boot-receipts.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out,indent=2))
