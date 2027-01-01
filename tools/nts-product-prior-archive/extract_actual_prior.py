"""Original public sanitized source and callback replay, never reauthenticates
NTS or grants market/current authority. Only arithmetic fixtures for Java."""
import json,sys,pathlib,hashlib,zipfile
from rolling_reference_chain import RollingReferenceChain
from fixed_envelope_study import FixedEnvelope
from prior_point_envelope import PriorPointEnvelope
from projection_study import Point,build_hull
from web_monotonic_mapping_study import Sample,calibrate_many,prior_worker_elapsed,verify_worker_callback

IDS=(18404296308,18403987054,18404320765)
DIGESTS=('0086bdf7644a21a1c7124ee5260263163647164041595468f9084b17d4d20036','c756f3365fb6e71903b25aa35eaa2644ca4844527a4d533882c9c9bc6b55f6c3','a395c0b99a7180f9c3932223688872350ee41250d9601e7f3f2af57fa3550ae7')
PARTS=(('0ac47a0973a6dd85714221cdfc7a83e19b306ce50d62a31bd8cc2c91a5e16b1b',4349),('98a1e1e1485f1cda3c041e4fd2a2ef06d45f56789c25d13c330471650ff3f62a',1474))
def sha(raw):return hashlib.sha256(raw).hexdigest()
def take(root):
 z=[]
 for id,h in zip(IDS,DIGESTS):
  p=root/f'source-turnover-{id}.zip'
  assert sha(p.read_bytes())==h
  x=zipfile.ZipFile(p);assert x.testzip() is None;z.append(x)
 return z

def one(summary,z,i,output):
 raw=z.read('part-000.jsonl');h,n=PARTS[i-1];assert sha(raw)==h
 lines=raw.splitlines();assert len(lines)==n
 native=json.loads(summary.read(f'reconnect-segment-{i}/nts-source.json'))
 allrows=[json.loads(v) if isinstance(v,str) else v for v in native['rows']];allos=[json.loads(v) if isinstance(v,str) else v for v in native['os']];chain=None;env=None;refs=None;proof=None;mapping=None;pending=None;cutoff=None
 samples={}; slices={}; decisions=[]; observed=[];calls=0
 def source(p,packet):
  nonlocal chain,env,refs,proof
  session=packet['session'];first=p['firstIndex'];count=p['acceptedCount'];k=(first,count)
  assert p['rows']==allrows[:2]+allrows[2+first*2:2+count*2] and p['os']==allos[first:count]
  if chain is None:chain=RollingReferenceChain(session)
  refs=chain.accept(session,first,p['rows'],p['os']);assert refs is not None
  assert p['generation']==chain.generation and p['network']==chain.network
  assert p['capturedElapsed']>=refs[-1].delivered and p['capturedWall']>=refs[-1].delivered_wall
  f=p['fixed'];o=Point(f['originWall'],f['originElapsed'])
  if env is None:
   env=PriorPointEnvelope(FixedEnvelope(chain.generation,session,o,f['low'],f['high']))
   env.verify(session,[o],refs)
  else:assert env.origin==o and env.fixed.low==f['low'] and env.fixed.high==f['high']
  for idx,(r,c) in enumerate(zip(refs,p['os']),first):
   fields=(r.uid,r.wall,r.elapsed,r.low,r.high,c['osTime'],c['osElapsed'],c['osWall'],c['osEndElapsed'],c['osEndWall'],c['observedWall'],c['observedElapsed'])
   assert idx not in samples or samples[idx]==fields
   samples[idx]=fields
  slices[k]=True;proof=p

 for line in lines:
  r=json.loads(line)
  if 'event' in r:
   if r['event']=='completed':
    assert r['nativeAck'] and r['raw_and_dual_minute_agree'] and r['decision']=='WITHHELD' and pending is None
    decisions.append(r['minute'])
   continue
  calls+=1;assert r['id']==calls
  res=r['result'];assert res['ready'] is False and res['publish'] is False and not res.get('refused')
  m=r['mode'];d=json.loads(r['raw']) if r['raw'] else None
  if m=='calibrate':
   mapping=calibrate_many([Sample(**s) for s in d],d[0]['context'])
  elif m=='initial':
   source(d['proof'],d['packet']);cutoff=Point(d['packet']['wall'],d['packet']['elapsed'])
  elif m in ('step','prepare','finalize'):
   assert pending is None and mapping and proof and env
   if m=='step':
    source(d['data']['proof'],d['data']['packet']);cp=d['data']['packet'];cutoff=Point(cp['wall'],cp['elapsed'])
   w=res['web'];assert w['before']==r['before_us'] and w['wall_before']==r['wall_before']
   prior=prior_worker_elapsed(mapping,w['context'],w['perf'],w['wall'],w['before'],w['wall_before'])
   assert list(prior)==res['prior_elapsed_us']
   lo,hi=Point(w['wall'],prior[0]//1000),Point(w['wall'],(prior[1]+999)//1000)
   env.verify(env.session,[cutoff,lo,hi],refs)
   b=env.observed_range(lo,hi,refs)
   pending=(r,w,prior,lo,hi,b,env.at(lo),env.at(hi),env.fixed.at(lo),env.fixed.at(hi),proof)
  elif m=='callback':
   assert pending
   old,w,prior,lo,hi,b,al,ah,fl,fh,pr=pending
   assert d['serial']==old['result']['serial'] and d['after']==old['after_us'] and d['wall_after']==old['wall_after'] and res['callback_verified'] is True
   verify_worker_callback(mapping,w['context'],w['perf'],w['wall'],w['before'],d['after'],w['wall_before'],d['wall_after'],prior)
   observed.append((old['id'],pr['firstIndex'],pr['acceptedCount'],pr['capturedWall'],pr['capturedElapsed'],lo.wall,lo.elapsed,hi.elapsed,*al,*ah,*fl,*fh,*b))
   pending=None
 assert pending is None and len(decisions)==(13 if i==1 else 5) and len(observed)>100
 with output.open('a') as f:
  def line(*a):f.write('\t'.join(map(str,a))+'\n')
  line('SEGMENT',i,chain.generation,chain.network)
  for idx,fields in sorted(samples.items()):line('S',idx,*fields)
  for values in observed:line('P',*values)
 return {'segment':i,'actual_calls':calls,'actual_negative_completed':len(decisions),'mapped_callback_receipts':len(observed),'unique_sample_receipts':len(samples),'unique_slices':len(slices)}

if __name__=='__main__':
 root=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);output.write_text('')
 summary,onez,twoz=take(root)
 result=[one(summary,onez,1,output),one(summary,twoz,2,output)]
 print(json.dumps({'actual_original_public_sanitized':True,'cryptographic_reauthentication':False,'arithmetic_only':True,'results':result,'fixture_sha256':sha(output.read_bytes())}))
