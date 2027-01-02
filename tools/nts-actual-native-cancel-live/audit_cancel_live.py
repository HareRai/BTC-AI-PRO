"""Independent host checks, all original replay controls retained."""
import pathlib,hashlib,sys,json,types
from interval_study import require
from projection_study import Point
from dual_continuous_study import initial_pages,update_pages,page_points
def verify_stamps(rows,pages,proof,env,stamps,count):
    expected=[]
    for label,page in pages:
        for side,q in zip(('request','receive'),page_points(page)):
            a=env.at(q);f=env.fixed.at(q)
            require(f[0]<=a[0]<=a[1]<=f[1] and env.exact_pair(*a),'exact original prior REST point')
            require((q.wall,q.elapsed) not in stamps,'duplicate actual native REST point')
            stamps[(q.wall,q.elapsed)]=a
            expected.append(dict(label=label,side=side,wall=q.wall,elapsed=q.elapsed,low=a[0],high=a[1],
                **{k:proof[k] for k in ('firstIndex','acceptedCount','capturedWall','capturedElapsed')}))
    require(rows==expected and type(count) is int and count==len(stamps),'actual native REST stamp map vs exact Python differs')
    return len(expected)
def one(s,a,b):
    require(s.count(a)==1,'pinned replay insertion');return s.replace(a,b)
def main(root,tools):
    original=tools/'nts-actual-private-product-live'/'replay_source_turnover_segment.py';data=original.read_bytes()
    require(hashlib.sha256(data).hexdigest()=='e99cfc61423d2bbadea811be26aa4a634745121b023c74b5b03e6373b5eccd34','original replay hash')
    s=data.decode()
    s=one(s,'    for line in iter_lines(root/', '    stamps={};initial_count=rolling_count=0;final_observed=None\n    for line in iter_lines(root/')
    s=one(s,'                opened=e','''                q=json.loads(full)
                initial_count=verify_stamps(e['restStamps'],initial_pages(q['packet'],q['periods']),q['proof'],s.env,stamps,e['restStampCount'])
                require(initial_count==38,'actual full native REST map')
                opened=e''')
    s=one(s,'                checked_serial=last_callback;checks+=1','''                pages=update_pages(json.loads(last_action['raw'])['data']['packet']['updates']) if last_action['mode']=='step' else []
                rolling_count+=verify_stamps(e['restStamps'],pages,latest_proof,s.env,stamps,e['restStampCount'])
                if last_action['mode']=='finalize':final_observed=(e['low'],e['high'])
                checked_serial=last_callback;checks+=1''')
    s=one(s,'                completed.append(e[\'minute\'])','''                require(type(e['restStampCount']) is int and e['restStampCount']==len(stamps) and
                    (e['observedLow'],e['observedHigh'])==final_observed==s.dual.bound,'actual final ACK bound to original REST map')
                completed.append(e['minute'])''')
    s=one(s,'                cleanup=e','''                require(e['restMapCleared'] is True,'actual owner map not cleared')
                cleanup=e''')
    s=one(s,'    return dict(socket=opened','''    require(initial_count==38 and rolling_count>=2 and len(stamps)==initial_count+rolling_count,'actual rolling REST coverage')
    return dict(initial_rest_stamp_count=initial_count,rolling_rest_stamp_count=rolling_count,socket=opened''')
    s=one(s,'    stamps={};initial_count=rolling_count=0;final_observed=None',
        '    stamps={};initial_count=rolling_count=0;final_observed=None;actual_takes=matched=withheld=0')
    s=one(s,'                opened=e','''                require(e['nativeEpochBound'] is True and e['ownerGeneration']==s._owner_generation and
                    e['ownerJob']==e['profileRevision']==s._revision and e['ownerJob']>0,'actual original bound owner/profile')
                opened=e''')
    s=one(s,"                completed.append(e['minute'])",'''                require(e['finalSerial']==last_callback==last_action['result']['serial'],'actual one-use final serial')
                verdict=e['privateRollback']
                require(type(e['rollbackEndedElapsed']) is int and type(e['rollbackEndedWall']) is int and e['rollbackEndedElapsed']>=e['ackElapsed'],'actual rollback timing')
                if e['decision']=='CANDIDATE':
                    require(verdict in ('MATCHED_REHEARSAL','WITHHELD') and e['rollbackEndedElapsed']<=e['decisionDeadline'],'actual candidate native rollback')
                    raw=s.detach_native_pair(e['finalSerial'],session,opened['profileRevision'],opened['ownerGeneration'])
                    pair=json.loads(raw);require(len(pair)==2 and len(raw)<=240000,'original independently replayed private pair')
                    for leg in pair:
                        at=leg['at'];mt=leg['quote']['time'];w=e['rollbackEndedWall'];elapsed=e['rollbackEndedElapsed']
                        require(last_step['wall']<=at<=w and w-last_step['wall']<=2000 and
                            last_step['elapsed']<=elapsed<=e['decisionDeadline'] and elapsed-last_step['elapsed']<=2000 and
                            abs((w-last_step['wall'])-(elapsed-last_step['elapsed']))<=500 and
                            0<mt<=at and w-mt<=10000 and w//60000==last_step['wall']//60000,
                            'original raw rolling decision guard')
                    actual_takes+=1;matched+=verdict=='MATCHED_REHEARSAL';withheld+=verdict=='WITHHELD'
                else:
                    require(verdict=='NO_CANDIDATE' and s._pair_inbox.entry is None,'withheld actual decision not authorized')
                completed.append(e['minute'])''')
    s=one(s,"                cleanup=e",'''                require(e['nativeEpochRevoked'] is True and e['journalEmpty'] is True,'actual source epoch revoked and original SQLite remains empty')
                cleanup=e''')
    s=one(s,"                end=e",'''                require(e['actualCandidateTakes']==actual_takes and e['actualMatched']==matched and e['actualWithheld']==withheld and actual_takes==matched+withheld,'actual private take/rollback totals')
                end=e''')
    s=one(s,"    return dict(initial_rest_stamp_count", "    return dict(actual_takes=actual_takes,matched=matched,withheld=withheld,initial_rest_stamp_count")
    s=one(s,'    stamps={};initial_count=rolling_count=0;final_observed=None;actual_takes=matched=withheld=0',
        '    stamps={};initial_count=rolling_count=0;final_observed=None;actual_takes=matched=withheld=0;stop=None')
    s=one(s,"            elif e['event']=='end':",'''            elif e['event']=='original_lifecycle_stop':
                require(stop is None and len(completed)>=2 and e['completed_minutes']==sorted(completed) and
                    e['kind'] in ('USER','VISIBILITY','RISK_CHANGE') and e['originalActive'] is False and last_current is not None,
                    'actual original lifecycle stop missing')
                stop=e
            elif e['event']=='end':''')
    a0="""                require(e['controlled_cut'] is False and ((turnover is not None and turnover['kind']=='PLANNED_RETIREMENT' and e['duration_met'] is False) if first_segment else
                        (e['duration_met'] is True and e['duration_ms']>=240000 and study_end is not None and study_end['elapsed']-first_current['elapsed']>=240000)),'actual separate source segment termination mode')"""
    s=one(s,a0,'''                require(e['controlled_cut'] is False and turnover is None and refusal is None and stop is not None and
                    e['actualStop']==stop['kind'] and e['turnoverKind']=='' and e['duration_met'] is True,'actual original user stop only')''')
    s=one(s,"                require(e.get('turnoverKind')==(turnover['kind'] if first_segment else ''),'source retirement kind drift')",
        "                require(e.get('turnoverKind')=='' and stop is not None and e['actualStop']==stop['kind'],'original stop is not wire/source recovery')")
    s=one(s,'    return dict(actual_takes=', '    return dict(actual_stop=stop,actual_takes=')
    ns=types.ModuleType('exact_rest_live_replay');ns.__dict__.update(verify_stamps=verify_stamps,initial_pages=initial_pages,update_pages=update_pages)
    exec(compile(s,str(original),'exec'),ns.__dict__)
    from reconnect_audit import between
    mode=sys.argv[3];require(mode in ('USER','VISIBILITY','RISK_CHANGE'),'predeclared actual case')
    sa=ns.replay(root/'reconnect-segment-1',True)
    buttons=[json.loads(x) for x in (root/'nts-button-path.jsonl').open()]
    require([(x['segment'],x['event']) for x in buttons]==[(1,'original_poll_claimed'),(1,'original_poll_released')],'one actual explicit button invocation')
    claim,release=buttons
    require(claim['owner'] is True and claim['empty_profile_disabled'] is True and claim['selected_profile'] is True and claim['native_active'] is True and
            release['owner'] is False and release['all_cleanup'] is True and release['native_active'] is False,'original actual owner barrier')
    events=[json.loads(x) for x in (root/'nts-reconnect.jsonl').open()]
    def unique(k):
        rows=[e for e in events if e['event']==k];require(len(rows)==1,'actual event identity '+k);return rows[0]
    require(not any('renewal' in e['event'] or e['event']=='source_turnover' for e in events),'no automatic source restart')
    acquire=unique('acquisition');cancel=unique('original_user_cancel');result=unique('segment_result');rel=unique('segment_released');wait=unique('no_automatic_restart')
    require(cancel['kind']==sa['actual_stop']['kind']==wait['kind']==mode and cancel['oldGeneration']==claim['generation'] and cancel['newGeneration']>claim['generation'] and cancel['job']==claim['revision'] and
            cancel['originalActive'] is False and cancel['ownerStillHeld'] is True and cancel['noPendingRecovery'] is True,'actual native lifecycle action and revoked generation')
    require(result['passed'] is True and result['reads']==19 and all(rel[k] is True for k in ('sourceJoined','readerJoined','workerRevoked','uiCleared','ownerReleased','networkUnchanged')),'all original teardown barriers')
    require(wait['owner'] is False and wait['native_active'] is False and wait['pending_recovery'] is False and between(wait['start'],wait['point'])>=305000,'actual quiet period without automatic restart')
    mark=sa['actual_stop'];markPoint=dict(wall=mark['wall'],elapsed=mark['elapsed'])
    for a,b in ((claim['point'],acquire['waitStart']),(acquire['point'],sa['start']),(sa['lastCurrent'],cancel['before']),(cancel['before'],cancel['point']),
                (cancel['point'],markPoint),(markPoint,result['point']),(result['point'],rel['point']),(rel['point'],release['point']),(release['point'],wait['start'])):between(a,b)
    # Compare exact original risk/owner revision with original native worker configure.
    from long_audit_parts import iter_lines
    cfg=[row for l in iter_lines(root/'reconnect-segment-1'/'parts') if (row:=json.loads(l)).get('mode')=='configure_explicit']
    require(len(cfg)==1 and cfg[0]['revision']==claim['revision'] and cfg[0]['owner_generation']==claim['generation'],'original profile/owner linkage')
    require(all(e['ready'] is False and e['publish'] is False for e in events+buttons),'nonpublishing actual lifecycle')
    result=dict(actual_original_lifecycle_stop=True,case=mode,actual_completed=len(sa['decisions']),actual_callback_bindings=sa['native_prior_bindings'],
                initial_native_stamps=sa['initial_rest_stamp_count'],rolling_native_stamps=sa['rolling_rest_stamp_count'],
                actual_original_journal_empty=True,actual_candidate_takes=sa['actual_takes'],actual_matched_dual_rollbacks=sa['matched'],actual_withheld_dual_rollbacks=sa['withheld'],
                actual_no_automatic_restart_ms=between(wait['start'],wait['point']),ready=False,publish=False,actual_120m=False)
    (root/'independent-source-turnover-replay.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=='__main__':
    try:main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
    except Exception as e:
        r=dict(actual_native_rest_map=False,reason=str(e)[:300],ready=False,publish=False)
        (pathlib.Path(sys.argv[1])/'independent-source-turnover-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));raise
