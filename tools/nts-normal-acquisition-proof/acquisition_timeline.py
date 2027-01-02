"""Strict passive distinction between original owner claim and actual market capture."""
import json
from interval_study import require
from reconnect_audit import between
STAGES=('session_start','worker_configured','preflight_start','preflight_accepted','source_start','source_current','opening_accepted','market_marked')
def validate(t,r,initial,claim,first_os,warm,configured):
    require(set(t)=={'ownerJob','ownerGeneration','claimElapsed','marketAcquisitionElapsed','stages','ready','publish'} and
        t['ready'] is False and t['publish'] is False and t['ownerJob']==r['ownerJob']==initial['ownerJob']==claim['ownerJob'] and
        t['ownerGeneration']==r['ownerGeneration']==initial['ownerGeneration']==claim['ownerGeneration'],'exact distinct acquisition owner')
    require(type(t['claimElapsed']) is int and type(t['marketAcquisitionElapsed']) is int and
        t['claimElapsed']==initial['claimElapsed']==claim['claimElapsed'] and t['marketAcquisitionElapsed']==initial['acquisitionElapsed'] and
        0<=t['claimElapsed']<=t['marketAcquisitionElapsed'],'exact original distinct claim/market markers')
    stages=t['stages'];require(type(stages) is list and [s.get('stage') for s in stages]==list(STAGES) and
        all(set(s)=={'stage','wall','elapsed'} and type(s['wall']) is int and type(s['elapsed']) is int for s in stages),'one complete typed acquisition path')
    def point(x):return {k:x[k] for k in ("wall","elapsed")}
    for a,b in zip(stages,stages[1:]):between(point(a),point(b))
    a,b,c,d,e,f,g,h=stages
    require(t['claimElapsed']<=a['elapsed'] and
        a['wall']<=warm['wall_before']<=warm['wall_after']<=configured['wall_before']<=configured['wall_after']<=b['wall'],'actual original warm and configure call bracket')
    require(0<=d['elapsed']-c['elapsed']<=330100 and
        e['elapsed']<=first_os['osElapsed']<=first_os['observedElapsed']<=f['elapsed'],'actual preflight and first authenticated-source sample')
    require(first_os['generation']==r['source'] and first_os['network']==r['network'],'same archived original native source')
    require(g['elapsed']<=t['marketAcquisitionElapsed']<=h['elapsed']<=r['start']['elapsed']<=r['initialCutoff']['elapsed']<=r['handoff']['elapsed'] and
        r['handoff']['elapsed']-t['marketAcquisitionElapsed']<95000,'same actual original market capture and original deadline')
    between(point(h),r['start'])
    require(claim['point']['elapsed']>=t['claimElapsed'] and initial['point']['elapsed']>=r['firstCurrent']['elapsed'] and
        r['firstCurrent']['elapsed']>=r['handoff']['elapsed'],'actual owner and first market observation')
    return {'claimElapsed':t['claimElapsed'],'marketAcquisitionElapsed':t['marketAcquisitionElapsed'],'precollection_ms':t['marketAcquisitionElapsed']-t['claimElapsed'],'preflight_ms':d['elapsed']-c['elapsed'],'source_until_current_ms':f['elapsed']-e['elapsed'],'opening_wait_ms':g['elapsed']-f['elapsed']}
def verify_acquisition(root,r,initial,claim):
    from long_audit_parts import iter_lines
    data=json.loads((root/'acquisition.json').read_text())
    source=json.loads((root/'nts-source.json').read_text())
    require(type(source['os']) is list and len(source['os'])>=1 and type(source['os'][0]) is str,'actual source corroboration')
    calls=[]
    for line in iter_lines(root/'parts'):
        row=json.loads(line)
        if row.get('mode') in ('warm','configure_explicit'):calls.append(row)
    require([c['mode'] for c in calls]==['warm','configure_explicit'],'one original actual acquisition worker')
    return validate(data,r,initial,claim,json.loads(source['os'][0]),*calls)
