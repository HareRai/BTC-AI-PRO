"""Independent same-owner actual candidate short verification; not mandatory wire/120 acceptance."""
import json,pathlib,sys
from replay_callback_escape import replay,source_archive
from interval_study import require
from check_origin_receipts import check

def audit(root):
    p=list(root.glob('epoch-*'));require(len(p)==1 and p[0].is_dir() and not p[0].is_symlink(),'one actual native owner')
    logs=(root/'market-online.txt').read_text().splitlines();require(any('NORMAL_CONTINUATION12_PASS ready=false publish=false' in l for l in logs) and not any('NORMAL_CONTINUATION12_REFUSED' in l for l in logs),'actual instrument result')
    r=replay(p[0]);origin=check(p[0],50);rows=[json.loads(l) for l in logs if l.startswith('{')];require(len(rows)==2,'two actual typed lease observations');a,b=rows
    require(a['actual_normal_typed_lease'] is True and a['initial_reads']==19 and a['completed_minutes']>=12 and a['current_duration_ms']>=725000 and a['ownerJob']==r['ownerJob'] and a['ownerGeneration']==r['ownerGeneration'] and a['firstCurrentElapsed']==r['firstCurrent']['elapsed'] and a['completed_minutes']<=len(r['decisions']),'actual twelve minute typed certified lease')
    require(b['actual_owner_cleanup'] is True and b['ownerJob']==r['ownerJob'] and b['ownerGeneration']==r['ownerGeneration'] and b['ownerReleased'] is True and b['nativeActive'] is False and b['noRetry'] is True and all(x['ready'] is False and x['publish'] is False for x in rows),'actual owner stop and cleanup')
    duration=r['lastCurrent']['elapsed']-r['firstCurrent']['elapsed'];require(r['endKind']=='STOPPED' and r['turnover'] is None and r['refusal'] is None and duration>=725000 and len(r['decisions'])>=12,'original independent full interval')
    minutes=[x['minute'] for x in r['decisions']];require(minutes==list(range(minutes[0],minutes[-1]+1)),'actual contiguous completed minute grid')
    source,os=source_archive(p[0]);new_samples=[v for v in os if r['firstCurrent']['elapsed']<v['observedElapsed']<=r['lastCurrent']['elapsed']];require(len(new_samples)>=3,'actual receipt renewal during certified interval')
    return dict(actual_continuation12=True,actual_normal_independent_replay=True,actual_120m_reconnect=False,actual_wire_cut=False,actual_terminal_burst_witnessed=False,source_renewals_within_certified_interval=len(new_samples),origin=origin,epoch=r,ready=False,publish=False,cryptographic_reauthentication=False)
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1]);
    try:r=audit(root)
    except Exception as e:r=dict(actual_continuation12=False,actual_120m_reconnect=False,ready=False,publish=False,reason=str(e)[:300])
    (root/'independent-normal-continuation12.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r.get('actual_continuation12') is True else 1)
