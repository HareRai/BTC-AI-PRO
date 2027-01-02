"""Actual raw-only same-owner completion retry audit. No synthetic events.
Retain prior premium candidate, require original replay and exact contiguous
decision receipts. A missing actual stale-after-frozen branch is not a
positive targeted result."""
import json,pathlib,sys
from interval_study import require
from long_audit_parts import iter_lines
from audit_premium_lead_live import verify
def audit(root):
    r=verify(root)
    ep=next(root.glob('epoch-*'))
    final=None;take=None;step=None;waits=[];witnessed=[]
    for raw in iter_lines(ep/'parts'):
        e=json.loads(raw)
        if e.get('mode')=='step' and 'raw' in e:
            step=e
        elif e.get('mode')=='finalize':
            final=e;take=None
        elif e.get('mode')=='take_frozen':
            take=e
        elif e.get('event')=='step':
            if e['action']=='finalize_COMPLETION_STALE':
                require(final is not None and final['result']['conditional_decision_completed'] is True and final['result']['conditional_candidate_agreement'] is False,
                        'actual stale completion requires original withheld finalize')
                require(e['current'] is False and e['prepared'] is False and e['pending'] is False and e['state']=='checking','stale not accepted or current')
                if take is not None:
                    f=final['result']['serial'];m=e['wall']//60000;t=take['result']
                    require(json.loads(take['raw'])['serial']==f and t['minute']==m and t['publish'] is False and t['ready'] is False and t['current'] is False,
                            'actual stale frozen take identity')
                    waits.append(dict(minute=m,stale_serial=f,stale_sequence=e['next'],stale_wall=e['wall'],take_id=take['id'],retry_prepare=False))
            elif e['action']=='prepare_OK':
                for w in waits:
                    if e['wall']//60000==w['minute'] and e['next']>=w['stale_sequence']:
                        w['retry_prepare']=True
            step=None
        elif e.get('event')=='completed':
            for w in waits[:]:
                if e['minute']==w['minute']:
                    require(w['retry_prepare'] and e['finalSerial']>w['stale_serial'] and e['sequence']>w['stale_sequence'] and e['nativeAck'] is True and e['raw_and_dual_minute_agree'] is True,'actual fresh same-minute retry completion')
                    w.update(completed_serial=e['finalSerial'],completed_sequence=e['sequence'],completed_elapsed=e['elapsed'])
                    witnessed.append(w);waits.remove(w)
    require(not waits,'actual stale frozen result not retried to same-minute completion')
    return dict(actual_same_owner_contiguous=True,actual_stale_frozen_retry_observed=bool(witnessed),witnessed=witnessed,premium=r,ready=False,publish=False)
if __name__=='__main__':
    p=pathlib.Path(sys.argv[1])
    try:r=audit(p)
    except Exception as e:r=dict(actual_same_owner_contiguous=False,actual_stale_frozen_retry_observed=False,reason=str(e)[:300],ready=False,publish=False)
    (p/'independent-completion-retry-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r.get('actual_same_owner_contiguous') and r.get('actual_stale_frozen_retry_observed') else 1)
