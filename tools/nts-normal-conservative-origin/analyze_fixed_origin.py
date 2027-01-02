"""Offline geometry: predeclare candidate conservative OUTER origin margin
40ms (existing allowed <=100ms and original max 300ms). Do not rewrite
actual proof/model data, change time coordinates or claim actual acceptance.
Original prior-only individual endpoint values stay unchanged; candidate
wider outer minute/freshness checks can only withhold more. Original exact
terminal source revoke remains red, no counterfactual recovery simulated.
"""
import json,pathlib,hashlib,sys
OLD=20;CANDIDATE=40;EXTRA=CANDIDATE-OLD;MAX_WIDTH=300
def candidate(f):
    if type(f) is not dict or set(f)!={'originWall','originElapsed','low','high'} or any(type(x) is not int for x in f.values()):raise ValueError('fixed shape')
    a,b=f['low']-EXTRA,f['high']+EXTRA
    if not 0<b-a<=MAX_WIDTH or not f['originWall']-5000<=a<=b<=f['originWall']+5000:raise ValueError('original width/range')
    return dict(f,low=a,high=b)
def at(f,m):return f['low']+m-f['originElapsed'],f['high']+m-f['originElapsed']
def contained(f,m,a,b):
    x,y=at(f,m);return x<=a<=b<=y
def same_minute(f,m,minute,lo,hi):
    x,y=at(f,m)
    return all(v//60000==minute for v in (x,y,x+lo-m,y+hi-m))
def scan(root):
    mf=json.loads((root/'parts/manifest.json').read_text());pieces=[]
    for part in mf['parts']:
        p=root/'parts'/part['name'];data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==part['sha256'] and len(data)==part['bytes'] and len(data.splitlines())==part['records'];pieces.append(data)
    data=b''.join(pieces);assert hashlib.sha256(data).hexdigest()==mf['sha256'] and len(data)==mf['bytes'] and len(data.splitlines())==mf['records']
    f=json.loads((root/'nts-full.json').read_text())['proof']['fixed'];g=candidate(f);rows=0;worst=10**9;points=0;candidate_refusals=0;complete=0;would_withhold=[];action=None;step=None;terminal=None
    def check(m,a,b):
        nonlocal points,worst,candidate_refusals
        x,y=at(f,m);worst=min(worst,a-x,y-b);points+=1
        if not contained(g,m,a,b):candidate_refusals+=1
    for line in data.splitlines():
        e=json.loads(line)
        if 'event' not in e and e.get('mode') in ('step','prepare','finalize') and 'prior_elapsed_us' in e.get('result',{}):
            action=e
            if e['mode']=='step':step=json.loads(e['raw'])['data']['packet']
        elif e.get('event')=='prior_slice_binding':
            assert action is not None and action['result']['serial']==e['serial']
            lo,hi=action['result']['prior_elapsed_us'];lo=lo//1000;hi=(hi+999)//1000
            check(lo,e['leftLow'],e['leftHigh']);check(hi,e['rightLow'],e['rightHigh'])
            for s in e['restStamps']:check(s['elapsed'],s['low'],s['high'])
            rows+=1
        elif e.get('event')=='completed':
            assert step is not None and action['mode']=='finalize' and action['result']['serial']==e['finalSerial']
            lo,hi=action['result']['prior_elapsed_us'];lo=lo//1000;hi=(hi+999)//1000
            assert same_minute(f,step['elapsed'],e['minute'],lo,hi)
            complete+=1
            if not same_minute(g,step['elapsed'],e['minute'],lo,hi):would_withhold.append(e['minute'])
        elif e.get('event')=='source_turnover':
            a,b=e['actualLow'],e['actualHigh'];x,y=e['fixedLow'],e['fixedHigh']
            assert y-x==f['high']-f['low'] and (a<x or b>y)
            terminal={'actual':[a,b],'original_fixed':[x,y],'candidate_fixed':[x-EXTRA,y+EXTRA],'candidate_contains_same_terminal_interval':x-EXTRA<=a<=b<=y+EXTRA,'original_refused':True}
    return {'archive_sha256':mf['sha256'],'original_width':f['high']-f['low'],'candidate_width':g['high']-g['low'],'prior_callback_bindings':rows,'exact_bound_points_geometry':points,'min_actual_original_slack':worst,'candidate_prior_geometry_refusals':candidate_refusals,'original_completed':complete,'candidate_additional_minute_withholds':would_withhold,'terminal':terminal,'actual_new_runtime':False,'strict_pass':False}
if __name__=='__main__':
 out={str(p):scan(p) for p in map(pathlib.Path,sys.argv[1:])}
 print(json.dumps(out,indent=2))
