"""Independent host replay: exact Android raw public evidence, actual native
callback stamps, and exact original worker responses; no network, no trading,
no private ticket. Sanitized receipts cannot reauthenticate NTS cryptography."""
import sys,json,hashlib,pathlib
from product_private_pair_worker import ProductPairWorkerStudy
from interval_study import require
from projection_study import Point
from long_audit_parts import iter_lines
from prior_minute_receipt import verify_minute
from dual_continuous_study import initial_pages,update_pages,page_points
from rolling_native_receipt_study import evidence

def verify_stamps(rows,pages,proof,env,stamps,count):
    expected=[]
    for label,page in pages:
        for side,q in zip(('request','receive'),page_points(page)):
            a=env.at(q);f=env.fixed.at(q)
            require(f[0]<=a[0]<=a[1]<=f[1] and env.exact_pair(*a),'exact prior REST point')
            require((q.wall,q.elapsed) not in stamps,'duplicate actual native REST point')
            stamps[(q.wall,q.elapsed)]=a
            expected.append(dict(label=label,side=side,wall=q.wall,elapsed=q.elapsed,low=a[0],high=a[1],
                **{k:proof[k] for k in ('firstIndex','acceptedCount','capturedWall','capturedElapsed')}))
    require(rows==expected and type(count) is int and count==len(stamps),'actual native REST stamp map mismatch')
    return len(expected)

def source_archive(root):
    doc=json.loads((root/'nts-source.json').read_text())
    require(set(doc)=={'rows','os'} and all(type(doc[k]) is list for k in doc),'actual source archive shape')
    rows,os=doc['rows'],doc['os']
    require(3<=len(os)<=365 and len(rows)==2+2*len(os) and all(type(x) is str for x in rows+os),'actual source archive count and encoding')
    return [json.loads(x) for x in rows],[json.loads(x) for x in os]

def check_source(proof,archive):
    rows,os=archive;first=proof['firstIndex'];n=proof['acceptedCount']
    require(type(first) is int and type(n) is int and 0<=first<n<=len(os),'sealed slice archive bounds')
    require(proof['rows']==rows[:2]+rows[2+2*first:2+2*n] and proof['os']==os[first:n],'actual native proof differs from retained source archive')


def callback_refusal(e,last_action,last_step,last_callback,last_callback_row,opened,latest_proof,checks,actions,checked_serial,session):
    # This is an actual terminal guard, not an accepted result. No missing
    # completed decision, no arbitrary missing prior binding.
    require(last_action is not None and last_callback_row is not None and last_step is not None and opened is not None and latest_proof is not None and
        e['serial']==last_callback==last_action['result']['serial']==checked_serial+1 and checks+1==actions and
        e['mode']==last_action['mode'] and e['session']==session and e['ownerJob']==opened['ownerJob'] and
        e['ownerGeneration']==opened['ownerGeneration'] and e['wall']==last_step['wall'] and e['elapsed']==last_step['elapsed'] and
        e['first']==last_step['first'] and e['next']==last_step['next'],'actual terminal callback identity')
    p=e['diagnostic'];d=json.loads(p['denialEvidence'])
    require(p['active'] is True and p['sourceReason']=='conditional reference available' and
        d['phase']=='rolling_current_batch' and d['stage']=='fixed_current' and
        d['session']==session and d['generation']==latest_proof['generation'] and d['network']==latest_proof['network'] and
        d['ledgerReason']=='conditional reference available' and d['fixedReason'].startswith('current batch fixed escape actual=[') and
        d['acceptedCount']==p['acceptedCount'] and latest_proof['acceptedCount']<=d['acceptedCount']<=365 and
        d['batchWall']==last_step['wall'] and d['batchElapsed']==last_step['elapsed'] and
        last_callback_row['after_us']//1000<=d['pointElapsed']<=e['deadline']<=last_step['elapsed']+2000 and
        last_callback_row['wall_after']<=d['pointWall']<=last_step['wall']+2000 and
        abs((d['pointWall']-last_step['wall'])-(d['pointElapsed']-last_step['elapsed']))<=10 and
        d['priorDeliveryElapsed']<d['pointElapsed'] and d['priorDeliveryWall']<=d['pointWall'],
        'exact currentBatch refusal coordinate and source')
    return d

def replay(root):
    s=ProductPairWorkerStudy();expected_id=0;probes=[];last_action=None;last_step=None;last_callback=None
    completed=[];decisions=[];traces=0;end=None;cleanup=None;session=None;prefix=None;full=None;opened=None;first_current=None;last_current=None;worker=None;study_start=None;study_end=None;turnover=None;refusal=None;latest_proof=None;checks=0;actions=0;checked_serial=None;last_callback_row=None;callback_refused=False
    stamps={};initial_count=rolling_count=0;final_observed=None;actual_takes=matched=withheld=frozen=0;frozen_serial=None;last_frozen=None;archive=source_archive(root)
    for line in iter_lines(root/'parts'):
        e=json.loads(line);require(cleanup is None and (end is None or e.get('event')=='cleanup'),'events after old owner cleanup')
        if 'event' in e:
            require(refusal is None or e['event'] in ('source_turnover','rolling_end','cleanup'),'native event after actual terminal refusal')
            require(e['ready'] is False and e['publish'] is False,'no publication')
            if e['event']=='segment_open':
                require(opened is None and full is not None and e['session']==session,'exact segment open')
                q=json.loads(full)
                initial_count=verify_stamps(e['restStamps'],initial_pages(q['packet'],q['periods']),q['proof'],s.env,stamps,e['restStampCount'])
                require(initial_count==38 and e['nativeEpochBound'] is True and e['ownerGeneration']==s._owner_generation and
                    e['ownerJob']==e['profileRevision']==s._revision and e['ownerJob']>0,'actual original bound owner/profile/REST map')
                opened=e
            elif e['event']=='prior_slice_binding':
                require(last_action is not None and last_callback==last_action['result']['serial'] and checked_serial!=last_callback and
                    e['serial']==last_callback and e['mode']==last_action['mode'] and latest_proof is not None and e['nativeMappingVerified'] is True,
                    'exact native sealed source/callback identity')
                for k in ('firstIndex','acceptedCount','capturedWall','capturedElapsed'):
                    require(e[k]==latest_proof[k],'native proof cutoff changed')
                r=last_action['result'];w=r['web']['wall'];p=r['prior_elapsed_us']
                lo=Point(w,p[0]//1000);hi=Point(w,(p[1]+999)//1000)
                require((e['leftLow'],e['leftHigh'])==s.env.at(lo) and (e['rightLow'],e['rightHigh'])==s.env.at(hi) and
                    (e['low'],e['high'])==s.dual.bound,'exact native actual prior range differs from original Python')
                pages=update_pages(json.loads(last_action['raw'])['data']['packet']['updates']) if last_action['mode']=='step' else []
                rolling_count+=verify_stamps(e['restStamps'],pages,latest_proof,s.env,stamps,e['restStampCount'])
                if last_action['mode']=='finalize':final_observed=(e['low'],e['high'])
                checked_serial=last_callback;checks+=1
            elif e['event']=='completed':
                require(last_action is not None and last_action['mode']=='finalize' and
                        last_action['result'].get('conditional_decision_completed') is True and
                        last_callback==last_action['result']['serial'] and last_step is not None and
                        e['minute']==last_step['wall']//60000 and e['sequence']==last_step['next'] and
                        e['decision']==('CANDIDATE' if last_action['result']['conditional_candidate_agreement'] else 'WITHHELD') and
                        e['minute'] not in completed,'original finalized minute evidence')
                before=last_step
                # Actual native port still certifies the immutable FIXED
                # envelope, not the narrower prior-specific worker points.
                # Independently check both native coordinates AND the actual
                # original worker's prior-only observed interval from replay.
                point=Point(before['wall'],before['elapsed'])
                verify_minute(e['minute'],before['wall'],before['elapsed'],
                    s.env.fixed.at(point),s.env.at(point),s.dual.bound,
                    last_action['result']['prior_elapsed_us'],last_action['result']['web']['wall'])
                require(e['nativeAck'] is True and e['raw_and_dual_minute_agree'] is True and
                        before['elapsed']<=e['callbackConfirmedElapsed']<=e['ackElapsed']<=e['decisionDeadline']<=before['elapsed']+2000 and
                        before['wall']<=e['ackWall'] and abs((e['ackWall']-before['wall'])-(e['ackElapsed']-before['elapsed']))<=10,
                        'actual original current acknowledgement timing')
                require(e['restStampCount']==len(stamps) and (e['observedLow'],e['observedHigh'])==final_observed==s.dual.bound and e['finalSerial']==last_callback==last_action['result']['serial'],'actual final ACK and one-use final serial')
                verdict=e['privateRollback']
                require(type(e['rollbackEndedElapsed']) is int and type(e['rollbackEndedWall']) is int and e['rollbackEndedElapsed']>=e['ackElapsed'],'actual rollback timing')
                if e['decision']=='CANDIDATE':
                    require(verdict in ('MATCHED_REHEARSAL','WITHHELD') and e['rollbackEndedElapsed']<=e['decisionDeadline'],'actual native candidate rollback')
                    raw=s.detach_native_pair(e['finalSerial'],session,opened['profileRevision'],opened['ownerGeneration'])
                    pair=json.loads(raw);require(len(pair)==2 and len(raw)<=240000,'independently replayed private pair')
                    for leg in pair:
                        at=leg['at'];mt=leg['quote']['time'];w=e['rollbackEndedWall'];elapsed=e['rollbackEndedElapsed']
                        require(before['wall']<=at<=w and w-before['wall']<=2000 and before['elapsed']<=elapsed<=e['decisionDeadline'] and
                            elapsed-before['elapsed']<=2000 and abs((w-before['wall'])-(elapsed-before['elapsed']))<=500 and
                            0<mt<=at and w-mt<=10000 and w//60000==before['wall']//60000,'original raw rolling decision guard')
                    actual_takes+=1;matched+=verdict=='MATCHED_REHEARSAL';withheld+=verdict=='WITHHELD'
                    del raw,pair
                else:
                    require(verdict=='NO_CANDIDATE' and s._pair_inbox.entry is None,'withheld decision cannot authorize pair')
                    require((frozen_serial==last_callback)==last_action['result']['frozen_available'],'exact actual frozen take after final callback')
                    if frozen_serial==last_callback:
                        require(last_frozen is not None and e['ackElapsed']*1000<=last_frozen['before_us']<=last_frozen['after_us']<=e['decisionDeadline']*1000+999 and
                            last_frozen['result']['minute']==e['minute'],'actual frozen view bound to final ACK/deadline')
                completed.append(e['minute'])
                decisions.append(dict(minute=e['minute'],point=dict(wall=last_step['wall'],elapsed=last_step['elapsed']),
                    completed=True,nativeAck=True,raw_and_dual_minute_agree=True))
            elif e['event']=='step':
                require(last_step is not None and e['session']==session and e['first']==last_step['first'] and e['next']==last_step['next'] and
                        e['wall']==last_step['wall'] and e['elapsed']==last_step['elapsed'] and e['accepted'] is True,'actual same socket sequence')
                if e['current'] is True:
                    require(last_step['worker_current'] is True and e['caught_up'] is True,'exact actual current trace')
                    point=dict(wall=e['wall'],elapsed=e['elapsed'])
                    if first_current is None:first_current=point
                    last_current=point
                traces+=1
            elif e['event'] in ('source_cutoff_refused','source_proof_refused'):
                require(turnover is None and refusal is None and last_step is not None and e['session']==session and
                    e['first']==last_step['next'] and e['next']>=e['first'] and e['elapsed']>=last_step['elapsed'],'exact source refusal')
                refusal=e
            elif e['event']=='source_callback_refused':
                require(refusal is None and turnover is None,'single actual terminal source callback')
                callback_refusal(e,last_action,last_step,last_callback,last_callback_row,opened,latest_proof,checks,actions,checked_serial,session)
                callback_refused=True;refusal=e
            elif e['event']=='source_turnover':
                require(turnover is None and refusal is not None and e['sourceRevoked'] is True and len(completed)>=2 and
                    e['completed_minutes']==sorted(completed) and e['kind']=='ACTUAL_FIXED_ESCAPE' and
                    e['actualLow']<=e['actualHigh'] and e['fixedLow']<=e['fixedHigh'] and
                    (e['actualLow']<e['fixedLow'] or e['actualHigh']>e['fixedHigh']),'actual source escape')
                turnover=e
            elif e['event']=='rolling_end':
                require(type(e['duration_ms']) is int and e['duration_ms']>0 and e['same_socket'] is True and
                    e['completed_minutes']==sorted(completed) and len(completed)>=2 and e['steps']==traces and traces>20,'strict actual segment coverage')
                require(e['kind'] in ('STOPPED','WIRE_ENDED','FIXED_ESCAPE') and
                    (e['kind']=='FIXED_ESCAPE')==(turnover is not None),'typed terminal source outcome')
                end=e
            elif e['event']=='cleanup':
                require(checks+(1 if callback_refused else 0)==actions and checks>20 and end is not None and e['end']==end['kind'] and (not callback_refused or end['kind']=='FIXED_ESCAPE') and
                    all(e[k] is True for k in ('readerJoined','workerOwnerRevoked','sourceJoined','socketJoined','displayCleared')) and
                    e['timingFault'] is False and e['volumeFault'] is False and type(e['termination']) is str and
                    'phase=rolling' in e['termination'],'actual complete native cleanup')
                require(e['networkEnded']==(end['kind']=='WIRE_ENDED'),'actual wire disposition')
                if end['kind']!='WIRE_ENDED':require('cause=OWNER_CLOSE' in e['termination'],'actual owner close')
                cleanup=e
            else:raise ValueError('unknown original native trace')
            continue
        require(refusal is None,'worker call after actual terminal source refusal')
        expected_id+=1
        require(e['id']==expected_id and e['before_us']<=e['after_us'] and e['wall_before']<=e['wall_after'],'exact native call sequence')
        r=e['result'];require(type(r) is dict and r['ready'] is False and r['publish'] is False and not r.get('refused'),'worker failed/refused')
        mode=e['mode'];raw=e['raw'];d=json.loads(raw) if raw else None
        if mode=='warm':
            require(expected_id==1 and r.get('warm') is True,'actual worker warm')
            continue
        if mode=='configure_explicit':
            require(raw=='{"capital":"20000","risk":"1","cap":"150","min_rr":"1","notional":"30000","leverage":"2","fee":"0.05","slip":"0.02","funding":"0.01","max_rank":"98","max_active":2,"minutes":15,"shares":[50,30,20],"enabled":["趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"]}' and expected_id==2 and e['owner_generation']>0 and e['revision']>=0 and r==s.configure_explicit(raw,e['revision'],e['owner_generation']),'explicit original pane test profile')
            continue
        if mode=='probe':
            require(len(probes)<16,'predeclared calibration attempts')
            if worker is None:worker=r['context']
            require(worker==r['context'],'actual worker context changed')
            probes.append(dict(context=r['context'],before=e['before_us'],after=e['after_us'],wall_before=e['wall_before'],
                wall_after=e['wall_after'],web_perf=r['performance_us'],web_wall=r['wall']))
            continue
        if mode=='calibrate':
            require(d==probes and len(probes)==16,'exact native calibration samples')
            want=s.calibrate(d,d[0]['context']);probes=[]
        elif mode=='initial':
            want=s.initial(d);phase=d['phase'];latest_proof=d['proof'];check_source(latest_proof,archive)
            if phase=='prefix':prefix=raw
            else:full=raw
            session=d['packet']['session'];want.update(sha256=hashlib.sha256(raw.encode()).hexdigest(),phase=phase,session=session)
        elif mode in ('step','prepare','finalize'):
            w=r['web'];require(w['before']==e['before_us'] and w['wall_before']==e['wall_before'],'native dispatch coordinates')
            want=s.evaluate(mode,d['serial'],d['data'],w);want.update(web=w,sha256=hashlib.sha256(raw.encode()).hexdigest())
            require(actions==checks,'previous actual callback omitted native sealed slice check');actions+=1
            last_action=e
            if mode=='step':
                latest_proof=d['data']['proof'];check_source(latest_proof,archive)
                p=d['data']['packet'];last_step=dict(first=p['first'],next=p['first']+len(p['frames']),wall=p['wall'],elapsed=p['elapsed'],worker_current=want.get('conditional_current'))
        elif mode=='callback':
            require(last_action is not None and d['after']==last_action['after_us'] and d['wall_after']==last_action['wall_after'] and
                    d['serial']==last_action['result']['serial'],'exact native callback after original worker action')
            want=s.callback(d['serial'],d['after'],d['wall_after']);last_callback=d['serial'];last_callback_row=e
        elif mode=='take_frozen':
            require(last_action is not None and last_action['mode']=='finalize' and last_action['result']['frozen_available'] is True and
                last_callback==last_action['result']['serial']==d['serial'] and checked_serial==last_callback and frozen_serial!=last_callback and
                d['session']==session and d['revision']==opened['profileRevision'] and d['owner_generation']==opened['ownerGeneration'],'actual exact single-use frozen take')
            want=dict(s.take_frozen(**d),ready=False)
            require(want['ready'] is False and want['publish'] is False and want['current'] is False,'frozen noncurrent view only')
            frozen+=1;frozen_serial=last_callback;last_frozen=e
        else:raise ValueError('unknown actual worker call')
        require(r==want,'exact independent worker replay mismatch: '+mode)
    require(checks+(1 if callback_refused else 0)==actions and checks>20 and (not callback_refused or turnover is not None and end['kind']=='FIXED_ESCAPE'),'all actual original callback slice bindings except the exact terminal refusal')
    require(end is not None and cleanup is not None and len(completed)>=2 and traces>20 and not probes and s.pending is None and prefix is not None and full is not None,'incomplete actual same connection study')
    require((root/'nts-prefix.json').read_text()==prefix and (root/'nts-full.json').read_text()==full,'initial independent archive mismatch')
    require(opened is not None and first_current is not None and last_current is not None and worker is not None,'missing actual segment receipts')
    q=json.loads(full);p=q['packet']
    require(opened['startWall']==p['startWall'] and opened['startElapsed']==p['startElapsed'] and
            opened['initialWall']==p['wall'] and opened['initialElapsed']==p['elapsed'],'native raw initial coordinates')
    require(initial_count==38 and rolling_count>=2 and len(stamps)==initial_count+rolling_count,'actual rolling REST coverage')
    return dict(actual_takes=actual_takes,matched=matched,withheld=withheld,frozen=frozen,initial_rest_stamp_count=initial_count,rolling_rest_stamp_count=rolling_count,ownerJob=opened['ownerJob'],ownerGeneration=opened['ownerGeneration'],endKind=end['kind'],socket=opened['socket'],source=q['proof']['generation'],worker=worker,session=session,
        start=dict(wall=p['startWall'],elapsed=p['startElapsed']),initialCutoff=dict(wall=p['wall'],elapsed=p['elapsed']),
        handoff=dict(wall=opened['handoffWall'],elapsed=opened['handoffElapsed']),firstCurrent=first_current,lastCurrent=last_current,
        decisions=decisions,initialReads=19,initialVerified=True,independentReplay=True,ready=False,publish=False,
        cleanup=cleanup,calls=expected_id,steps=traces,duration_ms=end['duration_ms'] if end else None,network=q['proof']['network'],
        study_start=study_start,study_end=study_end,turnover=turnover,refusal=refusal,native_prior_bindings=checks)

if __name__=='__main__':
    import re
    root=pathlib.Path(sys.argv[1])
    try:
        paths=list(root.glob('epoch-*'))
        require(len(paths)==1 and paths[0].is_dir() and not paths[0].is_symlink(),'one actual native owner epoch')
        p=paths[0];r=replay(p)
        summary=(root/'market-online.txt').read_text()
        rows=[json.loads(l) for l in summary.splitlines() if l.startswith('{')]
        require(len(rows)==2,'two actual original button and cleanup observations')
        a,b=rows
        require(a['actual_normal_typed_lease'] is True and a['initial_reads']==19 and a['completed_minutes']>=4 and
            a['current_duration_ms']>=240000 and a['ownerJob']==r['ownerJob'] and a['ownerGeneration']==r['ownerGeneration'] and
            a['firstCurrentElapsed']==r['firstCurrent']['elapsed'] and a['completed_minutes']<=len(r['decisions']),'actual normal typed owner summary')
        require(b['actual_owner_cleanup'] is True and b['ownerJob']==r['ownerJob'] and b['ownerGeneration']==r['ownerGeneration'] and
            b['ownerReleased'] is True and b['nativeActive'] is False and b['noRetry'] is True and all(x['ready'] is False and x['publish'] is False for x in rows),'actual original stop/owner release')
        require(r['endKind']=='STOPPED' and r['turnover'] is None and r['refusal'] is None and r['lastCurrent']['elapsed']-r['firstCurrent']['elapsed']>=240000 and len(r['decisions'])>=4,'actual normal short independent replay interval')
        minutes=[x['minute'] for x in r['decisions']]
        require(minutes==list(range(minutes[0],minutes[-1]+1)),'short actual completed minute continuity')
        r.update(actual_normal_independent_replay=True,actual_120m_reconnect=False,actual_wire_cut=False,cryptographic_reauthentication=False,ready=False,publish=False)
    except Exception as e:
        r=dict(actual_normal_independent_replay=False,reason=str(e)[:300],ready=False,publish=False)
    (root/'independent-normal-replay.json').write_text(json.dumps(r,indent=2))
    print(json.dumps(r))
    sys.exit(0 if r.get('actual_normal_independent_replay') is True else 1)
