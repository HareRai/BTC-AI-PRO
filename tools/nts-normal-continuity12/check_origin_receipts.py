"""Independent read-only origin provenance check; not market/recovery acceptance.
Use exact audited worker dependency path (origin math is unchanged); never alter receipts.
"""
import argparse,hashlib,json,pathlib
from rolling_reference_chain import RollingReferenceChain
from dual_continuous_study import initial_envelope
from projection_study import Point

def check(root,margin):
    if type(margin) is not int or margin not in (20,40,50):raise ValueError('predeclared study margin')
    outputs=[];chain=None;fixed=None
    for name in ('nts-prefix.json','nts-full.json'):
        data=(root/name).read_bytes();p=json.loads(data)['proof'];f=p['fixed'];sid=p['marketSession']
        if chain is None:chain=RollingReferenceChain(sid)
        if p['ready'] is not False or p['publish'] is not False:raise ValueError('nonpublication')
        refs=chain.accept(sid,p['firstIndex'],p['rows'],p['os'])
        if refs is None or chain.generation!=p['generation'] or chain.network!=p['network']:raise ValueError('source proof identity')
        if set(f)!={'originWall','originElapsed','low','high'} or any(type(v) is not int for v in f.values()):raise ValueError('fixed shape')
        if fixed is not None and f!=fixed:raise ValueError('fixed origin changed')
        o=Point(f['originWall'],f['originElapsed']);prior=[r for r in refs if r.available(o)]
        # Initial receipt slices can include later receipts; only those genuinely available at origin enter the hull.
        e=initial_envelope(chain.generation,sid,o,prior,margin)
        if (f['low'],f['high'])!=(e.low,e.high):raise ValueError('immutable predeclared origin mismatch')
        fixed=f
        outputs.append({'file':name,'sha256':hashlib.sha256(data).hexdigest(),'prior_count':len(prior),'slice_count':len(refs),'fixed':f,'width':f['high']-f['low']})
    return {'margin_ms':margin,'origin_receipts_exact':True,'proofs':outputs,'cryptographic_reauthentication':False,'market_pass':False,'strict_pass':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--margin',required=True,type=int,choices=(20,40,50));p.add_argument('epochs',nargs='+',type=pathlib.Path);q=p.parse_args()
    print(json.dumps({str(r):check(r,q.margin) for r in q.epochs},indent=2))
