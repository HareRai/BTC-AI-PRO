"""Supplement exact original replay: actual immutable prior premium settlement
must equal target, actual new premium must be accepted before current.
Do not turn an unwitnessed straddle into a tested wait branch."""
import json,pathlib,sys
from interval_study import require
from wait_target_4h import T
from audit_target_4h import audit
from risk_inputs import FIELDS

def scan_funding(lines,target):
    step=None;callback=None;last=None;last_before=None;refreshes=[];waits=[];current_after=[];phase_full=False
    for line in lines:
        e=json.loads(line)
        if e.get('mode')=='initial':
            p=json.loads(e['raw'])
            if p['phase']=='full':
                require(not phase_full,'duplicate original initial full')
                last=p['packet']['riskInputs']['premiumIndex']['raw']['data']['nextFundingTime']
                phase_full=True
        elif e.get('mode')=='step':
            step=e;callback=None
        elif e.get('mode')=='callback' and step:
            c=json.loads(e['raw'])
            if c['serial']==step['result']['serial'] and e['result']['callback_verified'] is True:callback=c['serial']
        elif e.get('event')=='step':
            require(step is not None and callback==step['result']['serial'] and phase_full,'exact actual premium step/callback')
            d=json.loads(step['raw'])['data'];p=d['packet'];f=d['proof']['fixed'];r=step['result']
            def interval(w,m):return (w,f['low']+m-f['originElapsed'],f['high']+m-f['originElapsed'])
            cut=interval(p['wall'],p['elapsed'])
            # Accepted unchanged original worker reply, not caller values.
            for u in p['updates']:
                if u['kind']!='risk' or u['name']!='premiumIndex':continue
                q=u['value'];a=interval(q['requested'],q['requestedElapsed']);b=interval(q['received'],q['receivedElapsed']);v=q['raw']['data'];new=v['nextFundingTime']
                if min(a)>=target:
                    require(last==target or refreshes,'exact prior premium target before replacement')
                    require(type(new) is int and new>max(cut) and new>target,'fresh future original premium after settlement')
                    refreshes.append({'serial':r['serial'],'request_after':[t-target for t in a],'response_after':[t-target for t in b],'new_next_funding':new})
                last=new
            if e['current'] is True and max(cut)<target:last_before=last
            # Actual conditional range used by the worker from native prior receipt.
            # The fixed envelope projected from actual worker elapsed range encloses both endpoints.
            lo,hi=r['prior_elapsed_us'];observed=(f['low']+lo//1000-f['originElapsed'],f['high']+(hi+999)//1000-f['originElapsed'])
            if r.get('diagnostic')=='MARKET_BOUNDARY_WAIT' and observed[0]<target<=observed[1] and last==target:
                require(r['conditional_current'] is False and r['needs']==[] and e['current'] is False and e['prepared'] is False and e['action']=='none','no current or refresh during exact funding boundary')
                waits.append({'serial':r['serial'],'observed_range':list(observed)})
            if e['current'] is True and min(cut)>=target:
                require(last_before==target and refreshes and last>max(cut),'current before actual original funding refresh')
                current_after.append({'serial':r['serial'],'wall':p['wall'],'elapsed':p['elapsed']})
            step=None;callback=None
    require(last_before==target and refreshes and current_after,'actual funding rollover not witnessed')
    return dict(actual_funding_rollover=True,actual_exact_straddle_wait=bool(waits),straddle_wait_receipts=waits,prior_next_funding=last_before,premium_refreshes=refreshes,first_current_after_funding=current_after[0],ready=False,publish=False)
if __name__=='__main__':
    p=pathlib.Path(sys.argv[1])
    try:
        r=audit(p)
        with (p/'nts-rolling.jsonl').open() as f:r['funding']=scan_funding(f,T)
        r['target_minute_completed']=T//60000 in r['completed_minutes']
    except Exception as e:r={'boundary_pair_restoration_pass':False,'strict_full_minutes_pass':False,'reason':str(e)[:220],'ready':False,'publish':False}
    (p/'independent-target-funding-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
    sys.exit(0 if r.get('boundary_pair_restoration_pass') and r.get('strict_full_minutes_pass') and r.get('funding',{}).get('actual_funding_rollover') and r.get('target_minute_completed') else 1)
