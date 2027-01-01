"""Archive arithmetic only: original accepted actual native REST request and receipt
coordinates and original immutable prior-only endpoint pairs. No reauth/current/strategy."""
import sys,json,hashlib,pathlib,zipfile
from rolling_reference_chain import RollingReferenceChain
from fixed_envelope_study import FixedEnvelope
from prior_point_envelope import PriorPointEnvelope
from projection_study import Point
from dual_continuous_study import initial_pages,update_pages,page_points

D={18411972210:'b0dc35e6d9441fbc9ab5d58e979a7a0f9062694fc840b8fc64b4ebdd87899ee6',18411906353:'71b0d39949caf7bb714d7b96235ca454cc40767c431e368959b677dbe54d1fd1',18412002146:'fb1cbd5bd0da1ffbd0d585d53bb4e73801b289b601f30382cb0e0ef23e0a7117'}
def sha(b):return hashlib.sha256(b).hexdigest()
def segment(s,z,i,out):
    raw=z.read('part-000.jsonl');manifest=json.loads(s.read(f'reconnect-segment-{i}/parts/manifest.json'))
    assert sha(raw)==manifest['sha256'] and len(raw)==manifest['bytes'] and len(raw.splitlines())==manifest['records']
    native=json.loads(s.read(f'reconnect-segment-{i}/nts-source.json'))
    allrows=[json.loads(v) for v in native['rows']];allos=[json.loads(v) for v in native['os']]
    chain=env=None;records=[];samples={};pending=None;calls=0;initial=0;rolling=0;last=None
    def source(p,packet):
        nonlocal chain,env
        first,count=p['firstIndex'],p['acceptedCount'];session=packet['session']
        assert p['rows']==allrows[:2]+allrows[2+2*first:2+2*count] and p['os']==allos[first:count]
        if chain is None:chain=RollingReferenceChain(session)
        refs=chain.accept(session,first,p['rows'],p['os']);assert refs is not None
        assert p['generation']==chain.generation and p['network']==chain.network and p['capturedElapsed']>=refs[-1].delivered and p['capturedWall']>=refs[-1].delivered_wall
        f=p['fixed'];origin=Point(f['originWall'],f['originElapsed'])
        if env is None:
            env=PriorPointEnvelope(FixedEnvelope(chain.generation,session,origin,f['low'],f['high']))
            env.verify(session,[origin],refs)
        else:assert env.origin==origin and (env.fixed.low,env.fixed.high)==(f['low'],f['high'])
        for idx,(r,c) in enumerate(zip(refs,p['os']),first):
            fields=(r.uid,r.wall,r.elapsed,r.low,r.high,c['osTime'],c['osElapsed'],c['osWall'],c['osEndElapsed'],c['osEndWall'],c['observedWall'],c['observedElapsed'])
            assert idx not in samples or samples[idx]==fields;samples[idx]=fields
        return refs
    def add_pages(p,packet,pages,refs,call_id,scope):
        pts=[q for _,page in pages for q in page_points(page)]
        if not pts:return
        env.verify(packet['session'],sorted(pts,key=lambda q:(q.elapsed,q.wall)),refs)
        for label,page in pages:
            for k,q in zip(('request','receive'),page_points(page)):
                a=env.at(q);f=env.fixed.at(q)
                assert f[0]<=a[0]<=a[1]<=f[1] and env.exact_pair(*a)
                records.append(('R',call_id,scope,label,k,p['firstIndex'],p['acceptedCount'],p['capturedWall'],p['capturedElapsed'],q.wall,q.elapsed,*a,*f))
    for line in raw.splitlines():
        r=json.loads(line)
        if 'event' in r:continue
        calls+=1;assert r['id']==calls
        result=r['result'];assert result['ready'] is False and result['publish'] is False and not result.get('refused')
        m=r['mode'];d=json.loads(r['raw']) if r['raw'] else None
        if m=='initial':
            refs=source(d['proof'],d['packet'])
            if d['phase']=='full':
                pages=initial_pages(d['packet'],d['periods']);assert len(pages)==19
                add_pages(d['proof'],d['packet'],pages,refs,calls,'initial');initial=len(pages)
        elif m=='step':
            assert pending is None
            p,packet=d['data']['proof'],d['data']['packet'];refs=source(p,packet);pages=update_pages(packet['updates'])
            pending=(r['result']['serial'],p,packet,pages,refs,calls)
        elif m=='callback' and pending:
            serial,p,packet,pages,refs,k=pending
            assert d['serial']==serial and result['callback_verified'] is True
            add_pages(p,packet,pages,refs,k,'rolling');rolling+=len(pages);pending=None
    assert pending is None and initial==19 and len(records)==2*(initial+rolling)
    with out.open('a') as f:
        def put(*a):f.write('\t'.join(map(str,a))+'\n')
        put('SEGMENT',i,chain.generation,chain.network)
        for idx,fields in sorted(samples.items()):put('S',idx,*fields)
        for r in records:put(*r)
    return dict(segment=i,calls=calls,initial_reads=initial,rolling_reads=rolling,actual_rest_points=len(records),distinct_pairs=len({(r[-4],r[-3]) for r in records}))
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);out.write_text('')
    zz={}
    for k,h in D.items():
        p=root/f'artifact-{k}.zip';assert sha(p.read_bytes())==h
        z=zipfile.ZipFile(p);assert z.testzip() is None;zz[k]=z
    rs=[segment(zz[18411972210],zz[k],i,out) for i,k in enumerate((18411906353,18412002146),1)]
    print(json.dumps(dict(actual_archived_rest_arithmetic=True,segments=rs,sha256=sha(out.read_bytes()),cryptographic_reauthentication=False,ready=False,publish=False)))
