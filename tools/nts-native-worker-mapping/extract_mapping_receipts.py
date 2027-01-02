"""Reproduce the exact archived real original worker native probes, declared
sixteen calibration sets and causal callbacks. No UTC or market readiness."""
import json,sys,pathlib
from extract_actual_prior import take,PARTS,sha
from web_monotonic_mapping_study import Sample,calibrate_many,prior_worker_elapsed,verify_worker_callback,actual_worker_elapsed

def segment(z,i,out):
 raw=z.read('part-000.jsonl');h,n=PARTS[i-1];assert sha(raw)==h and len(raw.splitlines())==n
 probes=[];mapping=None;pending=None;calibrations=0;checks=0
 def line(*v):out.write('\t'.join(map(str,v))+'\n')
 line('SEGMENT',i)
 for row in raw.splitlines():
  r=json.loads(row)
  if 'mode' not in r:continue
  m=r['mode'];res=r['result'];d=json.loads(r['raw']) if r['raw'] else None
  assert res['ready'] is False and res['publish'] is False and not res.get('refused')
  if m=='probe':
   assert pending is None and len(probes)<16
   probes.append(dict(context=res['context'],before=r['before_us'],after=r['after_us'],wall_before=r['wall_before'],wall_after=r['wall_after'],web_perf=res['performance_us'],web_wall=res['wall']))
  elif m=='calibrate':
   assert d==probes and len(probes)==16 and res['calibrated'] is True
   mapping=calibrate_many([Sample(**s) for s in probes],d[0]['context'])
   for p in probes:line('S',p['context'],p['before'],p['after'],p['wall_before'],p['wall_after'],p['web_perf'],p['web_wall'])
   line('C',mapping.context,mapping.anchor.before,mapping.anchor.after,mapping.anchor.web_perf,mapping.low,mapping.high)
   probes=[];calibrations+=1
  elif m in ('step','prepare','finalize'):
   assert mapping and pending is None and not probes
   w=res['web'];assert w['before']==r['before_us'] and w['wall_before']==r['wall_before']
   p=prior_worker_elapsed(mapping,w['context'],w['perf'],w['wall'],w['before'],w['wall_before'])
   assert list(p)==res['prior_elapsed_us']
   pending=(r,w,p)
  elif m=='callback':
   assert pending is not None
   q,w,p=pending;assert d['serial']==q['result']['serial'] and d['after']==q['after_us'] and d['wall_after']==q['wall_after'] and res['callback_verified'] is True
   args=(mapping,w['context'],w['perf'],w['wall'],w['before'],d['after'],w['wall_before'],d['wall_after'])
   assert verify_worker_callback(*args,p)
   actual=actual_worker_elapsed(*args)
   line('P',w['context'],w['perf'],w['wall'],w['before'],d['after'],w['wall_before'],d['wall_after'],*p,*actual)
   pending=None;checks+=1
 assert not probes and pending is None and checks==(1296 if i==1 else 434)
 return {'segment':i,'calibrations':calibrations,'callbacks':checks}

if __name__=='__main__':
 path=pathlib.Path(sys.argv[2]);_,a,b=take(pathlib.Path(sys.argv[1]))
 with path.open('w') as out:result=[segment(a,1,out),segment(b,2,out)]
 print(json.dumps({'actual_sanitized_archive':True,'new_live_test':False,'mapping_only':True,'results':result,'sha256':sha(path.read_bytes())}))
