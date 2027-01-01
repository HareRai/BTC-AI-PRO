"""Supplement to the exact independent original short replay, proving that
one predeclared NATURAL 4h boundary was actually crossed with all six
independently confirmed current pairs. No new market/time data or retiming.
"""
import json,hashlib,pathlib,sys
from app.archive import boundary
from interval_study import require
from replay_actual_rolling_lab import replay
from wait_target_4h import T,LAUNCH
from audit_refresh_order import audit_order
PERIODS={'1m','5m','15m','30m','1h','4h'}

def scan(lines,target):
    require(type(target) is int and boundary('4h',target)==target,'exact declared 4h target')
    step=None;callback=None;pairs={};before=[];after=[];minutes=[];seen_target_gap=False
    for line in lines:
        e=json.loads(line)
        if e.get('mode')=='step':step=e;callback=None
        elif e.get('mode')=='callback' and step:
            c=json.loads(e['raw'])
            if c['serial']==step['result']['serial'] and e['result']['callback_verified'] is True:callback=c['serial']
        elif e.get('event')=='completed':minutes.append(e['minute'])
        elif e.get('event')=='step':
            require(step is not None and callback==step['result']['serial'],'actual step callback missing')
            d=json.loads(step['raw'])['data'];p=d['packet'];f=d['proof']['fixed'];r=step['result']
            require(e['wall']==p['wall'] and e['elapsed']==p['elapsed'] and e['accepted'] is True and e['next']==r['next_frame'],'exact step trace')
            def interval(w,m):
                return (w,f['low']+m-f['originElapsed'],f['high']+m-f['originElapsed'])
            cut=interval(p['wall'],p['elapsed'])
            for u in p['updates']:
                if u['kind']!='period' or u['name'] not in PERIODS:continue
                k=u['name'];pages=u['pair'];require(len(pages)==2,'two original pages')
                if not any(q['end']==target for q in pages):continue
                require(k not in pairs and all(q['end']==target for q in pages),'exact one completed pair per required cycle')
                stamps=[]
                for q in pages:
                    a=interval(q['requested'],q['requestedElapsed']);b=interval(q['received'],q['receivedElapsed'])
                    require(all(boundary(k,t)==target for t in (*a,*b)) and min(a)>=target,'all endpoint true target')
                    stamps.append(dict(request_after=[t-target for t in a],response_after=[t-target for t in b]))
                if k=='4h':require(min(stamps[0]['request_after'])>=22000,'4h provisional minimum violated')
                require(p['wall']>=pages[-1]['received'],'native cutoff after exact pages')
                pairs[k]={'serial':r['serial'],'stamps':stamps,'native_trace_elapsed':e['elapsed']}
            if e['current'] is True:
                require(r['conditional_current'] is True and e['caught_up'] is True and all(t//60000==p['wall']//60000 for t in cut),'current exact native + worker')
                if max(cut)<target:before.append({'wall':p['wall'],'elapsed':p['elapsed'],'serial':r['serial']})
                if min(cut)>=target:
                    require(set(pairs)==PERIODS,'current before all target pairs')
                    after.append({'wall':p['wall'],'elapsed':p['elapsed'],'serial':r['serial']})
            elif min(cut)>=target and set(pairs)!=PERIODS:
                require(e['prepared'] is False and e['action']=='none','analysis while simultaneous periods incomplete')
                seen_target_gap=True
            step=None;callback=None
    require(bool(before) and bool(after) and set(pairs)==PERIODS and seen_target_gap,'actual same-socket six-period target gap and restoration missing')
    require(before[-1]['wall']<target<=after[0]['wall'] and after[0]['wall']<target+120000,'target restoration within two observed minutes')
    require(any(m<target//60000 for m in minutes) and any(m>=target//60000 for m in minutes),'actual complete decisions before and after target')
    complete=list(range((before[0]['wall']+59999)//60000,after[-1]['wall']//60000));missing=sorted(set(complete)-set(minutes))
    return {'boundary_pair_restoration_pass':True,'target':target,'all_six_pairs':pairs,'first_current_before':before[0],'last_current_before':before[-1],
            'first_current_after':after[0],'last_current_after':after[-1],'completed_minutes':minutes,'full_minutes':complete,'missing_full_minutes':missing,'strict_full_minutes_pass':not missing,'ready':False,'publish':False}

def audit(root):
    host=json.loads((root/'target-host-schedule.json').read_text())
    require(host['target']==T and host['scheduled_launch']==LAUNCH and LAUNCH<=host['actual_host_launch']<=LAUNCH+2000,'predeclared host schedule')
    original=replay(root);require(original['conditional_short_study_pass'],'actual original raw short replay failed')
    raw=root/'nts-rolling.jsonl'
    with raw.open() as f:r=scan(f,T)
    with raw.open() as f:r["refresh_order"]=audit_order(f,T)
    r.update(original_replay=original,raw_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),scope='actual isolated Android, target four-hour, synthetic profile, no publication')
    return r
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1]);r={}
    try:r=audit(root)
    except Exception as e:r={'boundary_pair_restoration_pass':False,'strict_full_minutes_pass':False,'reason':str(e)[:220],'ready':False,'publish':False}
    (root/'independent-target-4h-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
    sys.exit(0 if r['boundary_pair_restoration_pass'] and r['strict_full_minutes_pass'] else 1)
