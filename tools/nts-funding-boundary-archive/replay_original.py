"""Independent host replay: exact Android raw public evidence, actual native
callback stamps, and exact original worker responses; no network, no trading,
no private ticket. Sanitized receipts cannot reauthenticate NTS cryptography."""
import sys,json,hashlib,pathlib
from rolling_worker_protocol import RollingWorkerStudy
from interval_study import require

def replay(root):
    s=RollingWorkerStudy();expected_id=0;probes=[];last_action=None;last_step=None;last_callback=None
    completed=[];traces=0;end=None;session=None;prefix=None;full=None
    file=root/'nts-rolling.jsonl'
    require(file.stat().st_size<=64*1024*1024,'public audit cap')
    for line in file.open():
        e=json.loads(line);require(end is None,'events after natural termination')
        if 'event' in e:
            require(e['ready'] is False and e['publish'] is False,'no publication')
            if e['event']=='completed':
                require(last_action is not None and last_action['mode']=='finalize' and
                        last_action['result'].get('conditional_decision_completed') is True and
                        last_callback==last_action['result']['serial'] and last_step is not None and
                        e['minute']==last_step['wall']//60000 and e['sequence']==last_step['next'] and
                        e['decision']==('CANDIDATE' if last_action['result']['conditional_candidate_agreement'] else 'WITHHELD') and
                        e['minute'] not in completed,'original finalized minute evidence')
                completed.append(e['minute'])
            elif e['event']=='step':
                require(last_step is not None and e['session']==session and e['first']==last_step['first'] and e['next']==last_step['next'] and
                        e['wall']==last_step['wall'] and e['elapsed']==last_step['elapsed'] and e['accepted'] is True,'actual same socket sequence')
                traces+=1
            elif e['event']=='end':
                require(e['duration_ms']>=240000 and e['duration_met'] is True and e['same_socket'] is True and
                        e['completed_minutes']==sorted(completed) and len(completed)>=2 and e['steps']==traces and traces>20,'strict short-study coverage')
                end=e
            else:raise ValueError('unknown original native trace')
            continue
        expected_id+=1
        require(e['id']==expected_id and e['before_us']<=e['after_us'] and e['wall_before']<=e['wall_after'],'exact native call sequence')
        r=e['result'];require(type(r) is dict and r['ready'] is False and r['publish'] is False  ,'worker failed/refused')
        if r.get('refused'):
            from rolling_worker_protocol import dispatch_raw
            import dual_continuous_study as D,inspect
            original=D.require
            diagnostics={}
            def report(condition,reason):
                if not condition:
                    f=inspect.currentframe().f_back
                    diagnostics.update(reason=reason,location=f.f_code.co_name)
                    for k in ('bound','replies','periods','needs'):
                        if k in f.f_locals:
                            v=f.f_locals[k];diagnostics[k]=sorted(v) if isinstance(v,set) else v
                    diagnostics['cutoff']=[f.f_locals['s'].wall,f.f_locals['s'].elapsed] if 's' in f.f_locals else None
                    if 'self' in f.f_locals and 'bound' in f.f_locals:
                        o=f.f_locals['self'];bounds=f.f_locals['bound']
                        diagnostics['endpoint_risk']=[{'session':w.observation.generation, 'due':w.refresh_needs(t), 'premium_stamp':w.risk.observed['premiumIndex'][1], 'next_funding':w.risk.observed['premiumIndex'][2]['nextFundingTime']} for w,t in zip(o.workers,bounds)]

                return original(condition,reason)
            D.require=report
            try:
                try: s.evaluate(e['mode'],json.loads(e['raw'])['serial'],json.loads(e['raw'])['data'],r['web'])
                except ValueError as ex:
                    got=s.fail(ex);got.update(web=r['web'],sha256=hashlib.sha256(e['raw'].encode()).hexdigest());require(got==r,'exact refusal replay mismatch')
                    require(expected_id==690 and not probes,'expected terminal refusal')
                    print(json.dumps(dict(conditional_short_study_pass=False,exact_terminal_refusal=True,calls=expected_id,steps=traces,minutes=completed,diagnostics=diagnostics,ready=False,publish=False),ensure_ascii=False))
                    return dict(calls=expected_id,steps=traces,minutes=completed,diagnostics=diagnostics,exact_terminal_refusal=True)
                raise ValueError('actual refusal not reproduced')
            finally:D.require=original
        mode=e['mode'];raw=e['raw'];d=json.loads(raw) if raw else None
        if mode=='warm':
            require(expected_id==1 and r.get('warm') is True,'actual worker warm')
            continue
        if mode=='probe':
            require(len(probes)<16,'predeclared calibration attempts')
            probes.append(dict(context=r['context'],before=e['before_us'],after=e['after_us'],wall_before=e['wall_before'],
                wall_after=e['wall_after'],web_perf=r['performance_us'],web_wall=r['wall']))
            continue
        if mode=='calibrate':
            require(d==probes and len(probes)==16,'exact native calibration samples')
            want=s.calibrate(d,d[0]['context']);probes=[]
        elif mode=='initial':
            want=s.initial(d);phase=d['phase']
            if phase=='prefix':prefix=raw
            else:full=raw
            session=d['packet']['session'];want.update(sha256=hashlib.sha256(raw.encode()).hexdigest(),phase=phase,session=session)
        elif mode in ('step','prepare','finalize'):
            w=r['web'];require(w['before']==e['before_us'] and w['wall_before']==e['wall_before'],'native dispatch coordinates')
            want=s.evaluate(mode,d['serial'],d['data'],w);want.update(web=w,sha256=hashlib.sha256(raw.encode()).hexdigest())
            last_action=e
            if mode=='step':
                p=d['data']['packet'];last_step=dict(first=p['first'],next=p['first']+len(p['frames']),wall=p['wall'],elapsed=p['elapsed'])
        elif mode=='callback':
            require(last_action is not None and d['after']==last_action['after_us'] and d['wall_after']==last_action['wall_after'] and
                    d['serial']==last_action['result']['serial'],'exact native callback after original worker action')
            want=s.callback(d['serial'],d['after'],d['wall_after']);last_callback=d['serial']
        else:raise ValueError('unknown actual worker call')
        require(r==want,'exact independent worker replay mismatch: '+mode)
    require(end is not None and not probes and s.pending is None and prefix is not None and full is not None,'incomplete actual same connection study')
    require((root/'nts-prefix.json').read_text()==prefix and (root/'nts-full.json').read_text()==full,'initial independent archive mismatch')
    return dict(conditional_short_study_pass=True,scope='actual isolated Android same-socket foreground, synthetic profile, no publication',
                calls=expected_id,steps=traces,minutes=completed,session=session,duration_ms=end['duration_ms'],ready=False,publish=False,utc_authority_established=False)
if __name__=='__main__':
    root=pathlib.Path(sys.argv[1]);r=replay(root);pathlib.Path(sys.argv[2]).write_text(json.dumps(r,indent=2,ensure_ascii=False))
