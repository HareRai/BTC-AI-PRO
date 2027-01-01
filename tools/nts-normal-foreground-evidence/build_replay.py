"""Derive independent replay from exact prior actual verified code, not from a device verdict."""
import pathlib,hashlib,sys
base=pathlib.Path(sys.argv[1])
data=base.read_bytes()
assert hashlib.sha256(data).hexdigest()=='e99cfc61423d2bbadea811be26aa4a634745121b023c74b5b03e6373b5eccd34'
s=data.decode()
def one(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
one('from prior_minute_receipt import verify_minute','''from prior_minute_receipt import verify_minute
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
''')
one('def replay(root,first_segment):','def replay(root):')
one('            require(expected_id==2 and e[\'owner_generation\']>0','            require(raw==\'{"capital":"20000","risk":"1","cap":"150","min_rr":"1","notional":"30000","leverage":"2","fee":"0.05","slip":"0.02","funding":"0.01","max_rank":"98","max_active":2,"minutes":15,"shares":[50,30,20],"enabled":["趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"]}\' and expected_id==2 and e[\'owner_generation\']>0')
one("    for line in iter_lines(root/'parts'):","    stamps={};initial_count=rolling_count=0;final_observed=None;actual_takes=matched=withheld=frozen=0;frozen_serial=None;last_frozen=None;archive=source_archive(root)\n    for line in iter_lines(root/'parts'):")
one('                opened=e','''                q=json.loads(full)
                initial_count=verify_stamps(e['restStamps'],initial_pages(q['packet'],q['periods']),q['proof'],s.env,stamps,e['restStampCount'])
                require(initial_count==38 and e['nativeEpochBound'] is True and e['ownerGeneration']==s._owner_generation and
                    e['ownerJob']==e['profileRevision']==s._revision and e['ownerJob']>0,'actual original bound owner/profile/REST map')
                opened=e''')
one('                checked_serial=last_callback;checks+=1','''                pages=update_pages(json.loads(last_action['raw'])['data']['packet']['updates']) if last_action['mode']=='step' else []
                rolling_count+=verify_stamps(e['restStamps'],pages,latest_proof,s.env,stamps,e['restStampCount'])
                if last_action['mode']=='finalize':final_observed=(e['low'],e['high'])
                checked_serial=last_callback;checks+=1''')
one("                completed.append(e['minute'])",'''                require(e['restStampCount']==len(stamps) and (e['observedLow'],e['observedHigh'])==final_observed==s.dual.bound and e['finalSerial']==last_callback==last_action['result']['serial'],'actual final ACK and one-use final serial')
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
                completed.append(e['minute'])''')
start=s.index("            elif e['event']=='study_start':")
end=s.index("            else:raise ValueError('unknown original native trace')",start)
s=s[:start]+'''            elif e['event'] in ('source_cutoff_refused','source_proof_refused'):
                require(turnover is None and refusal is None and last_step is not None and e['session']==session and
                    e['first']==last_step['next'] and e['next']>=e['first'] and e['elapsed']>=last_step['elapsed'],'exact source refusal')
                refusal=e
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
                require(checks==actions and checks>20 and end is not None and e['end']==end['kind'] and
                    all(e[k] is True for k in ('readerJoined','workerOwnerRevoked','sourceJoined','socketJoined','displayCleared')) and
                    e['timingFault'] is False and e['volumeFault'] is False and type(e['termination']) is str and
                    'phase=rolling' in e['termination'],'actual complete native cleanup')
                require(e['networkEnded']==(end['kind']=='WIRE_ENDED'),'actual wire disposition')
                if end['kind']!='WIRE_ENDED':require('cause=OWNER_CLOSE' in e['termination'],'actual owner close')
                cleanup=e
''' + s[end:]
one("            want=s.initial(d);phase=d['phase'];latest_proof=d['proof']","            want=s.initial(d);phase=d['phase'];latest_proof=d['proof'];check_source(latest_proof,archive)")
one("                latest_proof=d['data']['proof']","                latest_proof=d['data']['proof'];check_source(latest_proof,archive)")
one("        else:raise ValueError('unknown actual worker call')","""        elif mode=='take_frozen':
            require(last_action is not None and last_action['mode']=='finalize' and last_action['result']['frozen_available'] is True and
                last_callback==last_action['result']['serial']==d['serial'] and checked_serial==last_callback and frozen_serial!=last_callback and
                d['session']==session and d['revision']==opened['profileRevision'] and d['owner_generation']==opened['ownerGeneration'],'actual exact single-use frozen take')
            want=dict(s.take_frozen(**d),ready=False)
            require(want['ready'] is False and want['publish'] is False and want['current'] is False,'frozen noncurrent view only')
            frozen+=1;frozen_serial=last_callback;last_frozen=e
        else:raise ValueError('unknown actual worker call')""")
one("    require((end is not None or first_segment and turnover is not None and turnover['kind']=='ACTUAL_FIXED_ESCAPE') and cleanup is not None and len(completed)>=2 and traces>20 and not probes and s.pending is None and prefix is not None and full is not None,'incomplete actual same connection study')","    require(end is not None and cleanup is not None and len(completed)>=2 and traces>20 and not probes and s.pending is None and prefix is not None and full is not None,'incomplete actual same connection study')")
one("    return dict(socket=opened","    require(initial_count==38 and rolling_count>=2 and len(stamps)==initial_count+rolling_count,'actual rolling REST coverage')\n    return dict(actual_takes=actual_takes,matched=matched,withheld=withheld,frozen=frozen,initial_rest_stamp_count=initial_count,rolling_rest_stamp_count=rolling_count,ownerJob=opened['ownerJob'],ownerGeneration=opened['ownerGeneration'],endKind=end['kind'],socket=opened")
# No source escape is declared passed by this short smoke-specific host.
s+='''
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
'''
# Original study_start/end not used by normal; they remain None in summary.
pathlib.Path(sys.argv[2]).write_text(s)
