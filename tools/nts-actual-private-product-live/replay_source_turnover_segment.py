"""Independent host replay: exact Android raw public evidence, actual native
callback stamps, and exact original worker responses; no network, no trading,
no private ticket. Sanitized receipts cannot reauthenticate NTS cryptography."""
import sys,json,hashlib,pathlib
from product_private_pair_worker import ProductPairWorkerStudy
from interval_study import require
from projection_study import Point
from long_audit_parts import iter_lines
from prior_minute_receipt import verify_minute

def replay(root,first_segment):
    s=ProductPairWorkerStudy();expected_id=0;probes=[];last_action=None;last_step=None;last_callback=None
    completed=[];decisions=[];traces=0;end=None;cleanup=None;session=None;prefix=None;full=None;opened=None;first_current=None;last_current=None;worker=None;study_start=None;study_end=None;turnover=None;refusal=None;latest_proof=None;checks=0;actions=0;checked_serial=None
    for line in iter_lines(root/'parts'):
        e=json.loads(line);require(cleanup is None and (end is None or e.get('event')=='cleanup'),'events after old owner cleanup')
        if 'event' in e:
            require(e['ready'] is False and e['publish'] is False,'no publication')
            if e['event']=='segment_open':
                require(opened is None and full is not None and e['session']==session,'exact segment open')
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
            elif e['event']=='study_start':
                point=dict(wall=e['wall'],elapsed=e['elapsed'])
                require(first_segment and study_start is None and first_current==point and last_current==point,'actual first current study start')
                study_start=point
            elif e['event']=='study_end':
                point=dict(wall=e['wall'],elapsed=e['elapsed'])
                require(not first_segment and study_end is None and last_current==point,'actual final current study end')
                study_end=point
            elif e['event'] in ('source_cutoff_refused','source_proof_refused'):
                require(first_segment and turnover is None and refusal is None and last_step is not None and e['session']==session and e['first']==last_step['next'] and e['next']>=e['first'] and e['elapsed']>=last_step['elapsed'],'first exact source refusal')
                refusal=e
            elif e['event']=='source_turnover':
                require(first_segment and turnover is None and e['sourceRevoked'] is True and len(completed)>=2 and e['completed_minutes']==sorted(completed),'real first source retirement')
                require(e['kind'] in ('PLANNED_RETIREMENT','ACTUAL_FIXED_ESCAPE'),'exact separate source kind')
                if e['kind']=='PLANNED_RETIREMENT':
                    require(refusal is None and last_current is not None and e['elapsed']-first_current['elapsed']>=240000 and e['sourceReason']=='owner stop','planned source retirement only')
                else:require(refusal is not None and e['actualLow']<=e['actualHigh'] and e['fixedLow']<=e['fixedHigh'] and (e['actualLow']<e['fixedLow'] or e['actualHigh']>e['fixedHigh']),'actual fixed escape not demonstrated')
                turnover=e
            elif e['event']=='end':
                require(type(e['duration_ms']) is int and e['duration_ms']>0 and e['same_socket'] is True and
                        e['completed_minutes']==sorted(completed) and len(completed)>=2 and e['steps']==traces and traces>20,'strict segment coverage')
                require(e['controlled_cut'] is False and ((turnover is not None and turnover['kind']=='PLANNED_RETIREMENT' and e['duration_met'] is False) if first_segment else
                        (e['duration_met'] is True and e['duration_ms']>=240000 and study_end is not None and study_end['elapsed']-first_current['elapsed']>=240000)),'actual separate source segment termination mode')
                end=e
            elif e['event']=='cleanup':
                require(checks==actions and checks>20,'all actual original callback slice bindings')
                require((end is not None or first_segment and turnover is not None and turnover['kind']=='ACTUAL_FIXED_ESCAPE') and e['readerJoined'] is True and e['workerOwnerRevoked'] is True and
                        type(e['termination']) is str and 'phase=rolling' in e['termination'] and 'cause=OWNER_CLOSE' in e['termination'] and
                        e['controlledCut'] is False and e['networkEnded'] is False and e['timingFault'] is False and e['volumeFault'] is False,
                        'unconfirmed old rolling owner cleanup or real network loss')
                require(e.get('turnoverKind')==(turnover['kind'] if first_segment else ''),'source retirement kind drift')
                cleanup=e
            else:raise ValueError('unknown original native trace')
            continue
        expected_id+=1
        require(e['id']==expected_id and e['before_us']<=e['after_us'] and e['wall_before']<=e['wall_after'],'exact native call sequence')
        r=e['result'];require(type(r) is dict and r['ready'] is False and r['publish'] is False and not r.get('refused'),'worker failed/refused')
        mode=e['mode'];raw=e['raw'];d=json.loads(raw) if raw else None
        if mode=='warm':
            require(expected_id==1 and r.get('warm') is True,'actual worker warm')
            continue
        if mode=='configure_explicit':
            require(expected_id==2 and e['owner_generation']>0 and e['revision']>=0 and r==s.configure_explicit(raw,e['revision'],e['owner_generation']),'explicit original pane test profile')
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
            want=s.initial(d);phase=d['phase'];latest_proof=d['proof']
            if phase=='prefix':prefix=raw
            else:full=raw
            session=d['packet']['session'];want.update(sha256=hashlib.sha256(raw.encode()).hexdigest(),phase=phase,session=session)
        elif mode in ('step','prepare','finalize'):
            w=r['web'];require(w['before']==e['before_us'] and w['wall_before']==e['wall_before'],'native dispatch coordinates')
            want=s.evaluate(mode,d['serial'],d['data'],w);want.update(web=w,sha256=hashlib.sha256(raw.encode()).hexdigest())
            require(actions==checks,'previous actual callback omitted native sealed slice check');actions+=1
            last_action=e
            if mode=='step':
                latest_proof=d['data']['proof']
                p=d['data']['packet'];last_step=dict(first=p['first'],next=p['first']+len(p['frames']),wall=p['wall'],elapsed=p['elapsed'],worker_current=want.get('conditional_current'))
        elif mode=='callback':
            require(last_action is not None and d['after']==last_action['after_us'] and d['wall_after']==last_action['wall_after'] and
                    d['serial']==last_action['result']['serial'],'exact native callback after original worker action')
            want=s.callback(d['serial'],d['after'],d['wall_after']);last_callback=d['serial']
        else:raise ValueError('unknown actual worker call')
        require(r==want,'exact independent worker replay mismatch: '+mode)
    require(checks==actions and checks>20,'all actual original callback slice bindings')
    require((end is not None or first_segment and turnover is not None and turnover['kind']=='ACTUAL_FIXED_ESCAPE') and cleanup is not None and len(completed)>=2 and traces>20 and not probes and s.pending is None and prefix is not None and full is not None,'incomplete actual same connection study')
    require((root/'nts-prefix.json').read_text()==prefix and (root/'nts-full.json').read_text()==full,'initial independent archive mismatch')
    require(opened is not None and first_current is not None and last_current is not None and worker is not None,'missing actual segment receipts')
    q=json.loads(full);p=q['packet']
    require(opened['startWall']==p['startWall'] and opened['startElapsed']==p['startElapsed'] and
            opened['initialWall']==p['wall'] and opened['initialElapsed']==p['elapsed'],'native raw initial coordinates')
    return dict(socket=opened['socket'],source=q['proof']['generation'],worker=worker,session=session,
        start=dict(wall=p['startWall'],elapsed=p['startElapsed']),initialCutoff=dict(wall=p['wall'],elapsed=p['elapsed']),
        handoff=dict(wall=opened['handoffWall'],elapsed=opened['handoffElapsed']),firstCurrent=first_current,lastCurrent=last_current,
        decisions=decisions,initialReads=19,initialVerified=True,independentReplay=True,ready=False,publish=False,
        cleanup=cleanup,calls=expected_id,steps=traces,duration_ms=end['duration_ms'] if end else None,network=q['proof']['network'],
        study_start=study_start,study_end=study_end,turnover=turnover,refusal=refusal,native_prior_bindings=checks)
