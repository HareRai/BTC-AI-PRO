"""Independent real normal candidate stream plus explicit lead-wait evidence.
No observed branch = incomplete targeted study, not a positive acceptance."""
import json,pathlib,sys
from interval_study import require
from long_audit_parts import iter_lines
from replay_normal_foreground import replay
from reconnect_audit import between

def verify(root):
    paths=list(root.glob('epoch-*'))
    require(len(paths)==1 and paths[0].is_dir() and not paths[0].is_symlink(),'one actual normal owner')
    r=replay(paths[0]);lines=(root/'market-online.txt').read_text().splitlines()
    require(any('NORMAL_PREMIUM_LEAD_PASS ready=false publish=false' in l for l in lines) and not any('NORMAL_PREMIUM_LEAD_REFUSED' in l for l in lines),'original terminal outcome')
    observations=[json.loads(l) for l in lines if l.startswith('{')]
    require(len(observations)==2,'actual original button/stop observations')
    a,b=observations
    require(a['actual_normal_typed_lease'] is True and a['initial_reads']==19 and a['completed_minutes']>=12 and a['current_duration_ms']>=720000 and a['ownerJob']==r['ownerJob'] and a['ownerGeneration']==r['ownerGeneration'] and a['firstCurrentElapsed']==r['firstCurrent']['elapsed'] and a['completed_minutes']<=len(r['decisions']),'actual 12-minute foreground')
    require(b['actual_owner_cleanup'] is True and b['ownerJob']==r['ownerJob'] and b['ownerGeneration']==r['ownerGeneration'] and b['ownerReleased'] is True and b['nativeActive'] is False and b['noRetry'] is True and all(x['ready'] is False and x['publish'] is False for x in observations),'actual stop/owner release')
    require(r['endKind']=='STOPPED' and r['turnover'] is None and r['refusal'] is None and between(r['firstCurrent'],r['lastCurrent'])>=720000 and len(r['decisions'])>=12,'actual same owner duration')
    m=[x['minute'] for x in r['decisions']]
    require(m==list(range(m[0],m[-1]+1)),'no missing same owner minute')
    step=None;callback=None;incomplete=[];witnessed=[]
    for raw in iter_lines(paths[0]/'parts'):
        e=json.loads(raw)
        if e.get('mode')=='step' and 'raw' in e:
            step=e;callback=None
        elif e.get('mode')=='callback' and 'raw' in e and step:
            q=json.loads(e['raw'])
            if q['serial']==step['result']['serial'] and e['result']['callback_verified'] is True:callback=q['serial']
        elif e.get('event')=='step':
            require(step is not None and callback==step['result']['serial'],'actual callback match')
            q=step['result'];p=json.loads(step['raw'])['data']['packet']
            if q.get('reason')=='conditional premium refresh lead boundary waiting, no refresh before both endpoints due':
                require(q['diagnostic']=='MARKET_BOUNDARY_WAIT' and q['conditional_current'] is False and q['needs']==[] and e['current'] is False and e['prepared'] is False and e['action']=='none','actual prefetch wait stays noncurrent, no preparation')
                incomplete.append(dict(wait_serial=q['serial'],wait_wall=p['wall'],refresh_serial=None))
            if any(u['kind']=='risk' and u.get('name')=='premiumIndex' for u in p['updates']):
                for w in incomplete:
                    if w['refresh_serial'] is None:w['refresh_serial']=q['serial'];w['refresh_wall']=p['wall']
            if e['current'] is True:
                for w in incomplete[:]:
                    if w['refresh_serial'] is not None:
                        w['fresh_current_serial']=q['serial'];w['fresh_current_wall']=p['wall'];witnessed.append(w);incomplete.remove(w)
            step=None;callback=None
    require(not incomplete,'candidate wait not followed by actual premium refresh and current')
    return dict(actual_normal_independent_replay=True,actual_premium_lead_wait_observed=bool(witnessed),actual_120m_reconnect=False,witnessed=witnessed,epoch=r,ready=False,publish=False)
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1])
    try:r=verify(root)
    except Exception as e:r=dict(actual_normal_independent_replay=False,actual_premium_lead_wait_observed=False,reason=str(e)[:300],ready=False,publish=False)
    (root/'independent-premium-lead-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r.get('actual_normal_independent_replay') and r.get('actual_premium_lead_wait_observed') else 1)
