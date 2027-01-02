"""Replay exact captured raw WS and REST application bodies, no network."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

from app.archive import boundary
from app.market import Invalid, STEPS
from closed_authority import ClosedAuthority
from closed_settlement_policy import MEASURED_SETTLE_MS, MEASURED_SETTLEMENT_PERIODS, verify_pair_settlement
from cross_period_coherence import require_nested
from phase8_period_isolation_online import (ALL_TOPICS, Book, OBSERVATIONS, SHADOW_TOPICS,
    LONG_MAX_RUN, MAX_RUN, DURATION, MIN_OBSERVATIONS, SAMPLE_INTERVAL, SAMPLE_GAP, MIN_SAMPLES,
    DECISION_BUDGET)
from phase8_quote_frame_recovery import decode


def check(directory,*,long_run=False):
    required=MIN_OBSERVATIONS if long_run else OBSERVATIONS
    max_run=LONG_MAX_RUN if long_run else MAX_RUN
    pages=[]
    for line in (directory/'raw-pages.jsonl').open():
        row=json.loads(line)
        if row['sequence']!=len(pages)+1 or sha256(row['body'].encode()).hexdigest()!=row['body_sha256']:
            raise Invalid('raw REST sequence/integrity')
        body=json.loads(row['body'])
        if type(body.get('code')) is not int or body['code']!=0:
            raise Invalid('REST replay business response')
        pages.append({**row,'rows':body['data']})
    book=o=None
    sequence=used=0
    last_raw={}
    rolls=Counter()
    seen_obs=[]
    attempts={}
    decision_deadlines={}
    valid={}
    gates=Counter()
    summary=None
    end=False
    previous=None
    first_observation=None
    sample_first=sample_last=None
    sample_count=sample_max_gap=0
    monitor_result=None
    for line in (directory/'shadow-ledger.jsonl').open():
        row=json.loads(line);sequence+=1
        w,e=row['wall'],row['elapsed']
        if row['seq']!=sequence or end or (previous and (w<previous[0] or e<previous[1])):
            raise Invalid('ledger sequence')
        previous=(w,e)
        event=row['event']
        if event=='start':
            if book is not None or row['topics']!=list(ALL_TOPICS) or row['observations']!=required or row.get('max_run')!=max_run or row.get('required_duration_ms')!=(DURATION if long_run else None) or row.get('close_settle_ms')!=MEASURED_SETTLE_MS or row.get('close_settle_periods')!=list(MEASURED_SETTLEMENT_PERIODS):
                raise Invalid('ledger start')
            book=Book(w,e);continue
        if book is None:
            raise Invalid('missing start')
        if event in ('frame','tick'):
            raw=row.get('frame')
            incidents=book.advance(w,e,raw)
            if incidents!=row['incidents']:
                raise Invalid('incident replay mismatch')
            # Independently derive every observed same-coordinate rollback
            # from actual raw rows; never use an authority-derived value.
            if raw is not None:
                text=decode(raw)
                if text!='Ping':
                    obj=json.loads(text);topic=obj.get('dataType')
                    if topic in SHADOW_TOPICS and obj.get('data'):
                        period=SHADOW_TOPICS[topic]
                        for k in obj['data']:
                            t,v=k['T'],Decimal(str(k['v']))
                            if w>=t+STEPS[period]:
                                continue
                            old=last_raw.get(period)
                            if old is not None and old[0]==t and v<old[1]:
                                rolls[period]+=1
                            last_raw[period]=(t,v)
        elif event=='authority_start':
            if o is not None:
                raise Invalid('duplicate authority start')
            o=ClosedAuthority(row['start_wall'],row['start_elapsed'])
        elif event=='paired':
            if o is None or row['sequence']!=used+2 or used+2>len(pages):
                raise Invalid('pair sequence')
            period=row['period'];pair=pages[used:used+2];used+=2
            if any(p['period']!=period or p['end']!=row['end'] for p in pair):
                raise Invalid('pair coordinates')
            if row['cutoff']>w or row['cutoff_elapsed']>e:
                raise Invalid('pair cutoff')
            verify_pair_settlement(period,pair)
            o.update(period,pair,row['cutoff'],row['cutoff_elapsed'])
            if o.ends[period]!=row['end']:
                raise Invalid('pair authoritative close')
            released=book.shadow.confirmed(period,pair,o.records[period],row['cutoff'],row['cutoff_elapsed'])
            if released!=row['released']:
                raise Invalid('quarantine release mismatch')
        elif event=='boundary_blocked':
            if o is None or o.missing(w)!=row['periods'] or '1m' not in row['periods']:
                raise Invalid('missing close not blocked')
        elif event=='decision_checkpoint':
            if o is None or o.missing(w) or o.ends['1m']!=row['target']:
                raise Invalid('decision missing closed history')
            if (row['deadline']-e>DECISION_BUDGET
                    or row['deadline']!=decision_deadlines.setdefault(row['number'],row['deadline'])):
                raise Invalid('renewed or extended decision budget')
            if row['state']['quote_witness']:
                attempts[row['number']]=row
        elif event=='decision_result':
            a=attempts.get(row['number'])
            if a is None or not a['state']['quote_witness'] or a['wall']!=row['assessed_at'] or a['elapsed']!=row['assessed_elapsed']:
                raise Invalid('decision without quote witness')
            if a['deadline']!=row['deadline'] or a['target']!=row['target']:
                raise Invalid('decision identity')
            if require_nested(o.records,a['wall'])!=row['coherence']:
                raise Invalid('cross-period witness replay mismatch')
            result=o.assess(a['wall'],a['elapsed'])
            if result!=row['result'] or result['publish'] or result['live_ready']:
                raise Invalid('historical engine replay mismatch')
            gates[str(result['global_strategy_filter'])]+=1
            st=row['state']
            if (st['quote_witness'] and st['quote_epoch']==a['state']['quote_epoch']
                    and e<=row['deadline'] and not o.missing(w)
                    and boundary('1m',w)==row['target']):
                valid[row['number']]=row
        elif event=='observation':
            d=valid.get(row['number'])
            if (d is None or row['target']!=d['target'] or row['decision_elapsed']!=d['elapsed']
                    or row['assessed_at']!=d['assessed_at'] or not row['state']['quote_witness']
                    or row['state']['quote_epoch']!=d['state']['quote_epoch']
                    or e>d['deadline'] or o.missing(w) or boundary('1m',w)!=d['target']
                    or row['original_live_ready'] is not False or row['publish'] is not False):
                raise Invalid('unsafe observation')
            if row['number']!=len(seen_obs)+1 or (seen_obs and row['target']!=seen_obs[-1]+60000):
                raise Invalid('nonconsecutive actual observations')
            seen_obs.append(row['target'])
            if first_observation is None:
                first_observation=(w,e)
        elif event=='quote_sample':
            if not long_run or not seen_obs or monitor_result is not None or not row['state']['quote_witness']:
                raise Invalid('invalid long quote sample')
            if sample_first is None:
                if (w,e)!=first_observation:
                    raise Invalid('long sampling starts late')
                sample_first=e
            else:
                gap=e-sample_last
                if not 0<gap<=SAMPLE_GAP or e<sample_first+sample_count*SAMPLE_INTERVAL:
                    raise Invalid('long sample clock/gap')
                sample_max_gap=max(sample_max_gap,gap)
            sample_last=e
            sample_count+=1
        elif event=='monitor_complete':
            if (not long_run or monitor_result is not None or len(seen_obs)!=required
                    or sample_first is None or sample_count<MIN_SAMPLES
                    or e-sample_first<DURATION or sample_last-sample_first<DURATION-SAMPLE_GAP
                    or not 0<=e-sample_last<=SAMPLE_GAP or not row['state']['quote_witness']
                    or o.missing(w) or boundary('1m',w)!=seen_obs[-1]):
                raise Invalid('long monitor incomplete')
            monitor_result=dict(samples=sample_count,first_elapsed=sample_first,last_elapsed=sample_last,
                                max_gap_ms=sample_max_gap,duration_ms=e-sample_first)
            if monitor_result!=row['stats']:
                raise Invalid('long monitor result mismatch')
        elif event=='summary':
            if (row['completed_observations']!=len(seen_obs) or row['http_attempts']!=used
                    or len(seen_obs)!=required or row['first_end']!=seen_obs[0]
                    or row['last_end']!=seen_obs[-1] or row['required']!=required or not rolls
                    or (long_run and (monitor_result is None or row.get('monitor')!=monitor_result))):
                raise Invalid('incomplete isolation research')
            summary=row
        elif event=='end':
            if not row['success'] or summary is None:
                raise Invalid('failed isolation research')
            end=True
        else:
            # A real failed/blocked experiment is not reclassified as success.
            raise Invalid('blocked, failed or unknown ledger event: '+event)
        predicted=book.state(w,e)
        if predicted!=row['state'] or predicted['publish'] or predicted['live_ready']:
            raise Invalid('state replay mismatch')
        if dict(rolls)!=predicted['shadow']['rollbacks']:
            raise Invalid('independent raw-volume counter mismatch')
    if not end or used!=len(pages) or len(seen_obs)!=required:
        raise Invalid('truncated ledger')
    return dict(records=sequence,actual_http_pages=used,observations=len(seen_obs),
                first_close=seen_obs[0],last_close=seen_obs[-1],rollbacks=dict(rolls),
                final_shadow=book.shadow.snapshot(),original_global_filters=dict(gates),
                independent_raw_replay=True,live_ready=False,publish=False,
                **({'monitor':monitor_result} if long_run else {}))


if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1])),ensure_ascii=False,indent=2))
