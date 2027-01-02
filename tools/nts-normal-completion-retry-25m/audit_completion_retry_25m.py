"""Exact prior runtime candidate, longer natural witness attempt only.
Prior 12m run passed contiguous coverage but did not witness stale take.
Never convert missing witness into targeted success."""
import json,pathlib,sys
from interval_study import require
from audit_completion_retry_live import audit
from reconnect_audit import between
def verify(root):
    r=audit(root)
    e=r['premium']['epoch']
    o=[json.loads(l) for l in (root/'market-online.txt').read_text().splitlines() if l.startswith('{')]
    require(len(o)==2 and o[0]['completed_minutes']>=25 and o[0]['current_duration_ms']>=1505000,'exact actual 25 minute instrumentation')
    require(between(e['firstCurrent'],e['lastCurrent'])>=1500000 and len(e['decisions'])>=25,'actual exact 25 minute independent coverage')
    return r|{'actual_25m_contiguous':True,'actual_120m_reconnect':False}
if __name__=='__main__':
    p=pathlib.Path(sys.argv[1])
    try:r=verify(p)
    except Exception as ex:r={'actual_25m_contiguous':False,'actual_stale_frozen_retry_observed':False,'reason':str(ex)[:300],'ready':False,'publish':False}
    (p/'independent-completion-retry-25m.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));sys.exit(0 if r.get('actual_25m_contiguous') and r.get('actual_stale_frozen_retry_observed') else 1)
