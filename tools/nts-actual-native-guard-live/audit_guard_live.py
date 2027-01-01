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
    ns=types.ModuleType('exact_rest_live_replay');ns.__dict__.update(verify_stamps=verify_stamps,initial_pages=initial_pages,update_pages=update_pages)
    exec(compile(s,str(original),'exec'),ns.__dict__)
    sys.path.insert(0,str(tools/'nts-actual-product-button'))
    import audit_button
    require(hashlib.sha256((tools/'nts-actual-product-button'/'audit_button.py').read_bytes()).hexdigest()=='233798c20153b52e84b409475a1a74c37fc3d572715a43bfef04399135b7a7b7','original button audit hash')
    counts=[]
    def replay(path,first):
        result=ns.replay(path,first);counts.append((result['initial_rest_stamp_count'],result['rolling_rest_stamp_count'],result['actual_takes'],result['matched'],result['withheld']));return result
    audit_button.replay=replay
    result=audit_button.verify(root)
    require(len(counts)==2,'two exact disjoint actual owner maps')
    result.update(actual_native_rest_map=True,initial_native_stamps=[x[0] for x in counts],rolling_native_stamps=[x[1] for x in counts],
                  actual_native_final_observed_ack=True,actual_private_positive_rollback=sum(x[3] for x in counts)>0,actual_candidate_takes=sum(x[2] for x in counts),
                  actual_matched_dual_rollbacks=sum(x[3] for x in counts),actual_withheld_dual_rollbacks=sum(x[4] for x in counts),actual_original_journal_empty=True)
    (root/'independent-source-turnover-replay.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
if __name__=='__main__':
    try:main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
    except Exception as e:
        r=dict(actual_native_rest_map=False,reason=str(e)[:300],ready=False,publish=False)
        (pathlib.Path(sys.argv[1])/'independent-source-turnover-replay.json').write_text(json.dumps(r,indent=2));print(json.dumps(r));raise
