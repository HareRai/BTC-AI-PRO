"""Independent replay of actual two isolated segments plus true network loss,
original policy plan/take, fresh evidence. No strategy publication or user APK.
"""
import json,pathlib,sys
from interval_study import require
from replay_controlled_segment import replay
from reconnect_audit import reconnect,between

def verify(root):
    host=[json.loads(l) for l in (root/'host-network-cut.jsonl').open()]
    require(len(host)==6 and host[0].get('event')=='actual_cut_command' and host[-1].get('event')=='network_reenabled','one actual host cut receipt')
    commands=[['shell','svc','data','disable'],['shell','svc','wifi','disable'],['shell','svc','wifi','enable'],['shell','svc','data','enable']]
    require([x.get('command') for x in host[1:-1]]==commands and all(x.get('returncode')==0 for x in host[1:-1]),'actual emulator interfaces not toggled')
    require(all(type(x.get('host_monotonic_ns')) is int for x in host) and all(a['host_monotonic_ns']<=b['host_monotonic_ns'] for a,b in zip(host,host[1:])),'host fault receipt monotonic order')
    rows=[json.loads(l) for l in (root/'nts-reconnect.jsonl').open()]
    names=['acquisition','cut_request','actual_network_lost','segment_result','segment_released','reconnect_plan','reconnect_take','acquisition','segment_result','segment_released']
    require([x.get('event') for x in rows]==names,'exact controlled reconnect event order')
    require(all(x['ready'] is False and x['publish'] is False for x in rows),'no publication')
    a,cut,lost,ra,release,plan,take,b,rb,release_b=rows
    require(a['segment']==ra['segment']==release['segment']==1 and b['segment']==rb['segment']==release_b['segment']==2,'segment ordinals')
    require(all(x['reads']==19 and x['passed'] is True for x in (ra,rb)),'actual fresh captures')
    require(all(x['sourceJoined'] is True and x['ownerReleased'] is True for x in (release,release_b)),'old owner/source still alive')
    require(lost['validatedDefault'] is False and lost['sourceRevoked'] is True and lost['sourceReason'] in
       ('network lost','network revoked','network capability revoked','network generation changed'),'actual network loss not demonstrated')
    require(0<=between(cut['point'],lost['point'])<=20000,'actual controlled loss timing')
    sa=replay(root/'reconnect-segment-1',True);sb=replay(root/'reconnect-segment-2',False)
    require(sa['network'].startswith(cut['network']+':'),'actual cut network identity')
    for s,r,rel,acq in ((sa,ra,release,a),(sb,rb,release_b,b)):
        s['acquisition']=acq['point']
        require(0<=between(acq['waitStart'],acq['point'])<=60000,'premarket wait separate')
        between(s['lastCurrent'],r['point']);between(r['point'],rel['point'])
    between(sa['lastCurrent'],cut['point']);between(lost['point'],ra['point']);between(release['point'],plan['point'])
    before={k:v for k,v in sa.items() if k not in ('cleanup','calls','steps','duration_ms','network')}
    after={k:v for k,v in sb.items() if k not in ('cleanup','calls','steps','duration_ms','network')}
    old=dict(point=lost['point'],cause='NETWORK',wireEligible=sa['cleanup']['networkEnded'],networkLost=True,
        timingFault=sa['cleanup']['timingFault'],volumeFault=sa['cleanup']['volumeFault'],
        workerOwnerRevoked=sa['cleanup']['workerOwnerRevoked'],readerJoined=sa['cleanup']['readerJoined'],ownerReleased=release['ownerReleased'],ready=False,publish=False)
    p={k:v for k,v in plan.items() if k not in ('event','ready','publish')}
    p.update(taken=take['point'],active=take['active'],rateWaitAtTake=take['rateWaitAtTake'],quotaWaitAtTake=take['quotaWaitAtTake'])
    require(take['taken'] is True,'original single retry take rejected')
    r=reconnect(before,old,p,after)
    return dict(r,actual_network_lost=True,old_source_joined=True,before_minutes=[d['minute'] for d in before['decisions']],
        after_minutes=[d['minute'] for d in after['decisions']],actual_short_reconnect=True,
        scope='actual isolated emulator controlled reconnect; synthetic profile; no publication; not 120min')
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1])
    try:r=verify(root)
    except Exception as e:r=dict(actual_short_reconnect=False,reason=str(e)[:300],ready=False,publish=False)
    (root/'independent-reconnect-replay.json').write_text(json.dumps(r,indent=2))
    print(json.dumps(r));sys.exit(0 if r.get('actual_short_reconnect') else 1)
