"""Replay archived *actual* quote frames through the extracted app collector.

No synthetic ACKs, no historical/K-line substitution, no network, no strategy
admission. Only trade and heartbeat/ack frames are supplied to the original
nine-channel parser; independent lastPrice data never enters the trade witness.
"""
import base64
import gzip
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import live_core as core
from app.strategy.config import DEFAULT
from live_observation import Observation

ROOT=Path(__file__).resolve().parents[2]
ARCHIVE=ROOT/'docs/acceptance/evidence/v08/raw-frame-recovery-20261230/original.zip'
DIGEST='cc9d0dbb2ba91e5dea5126cc605cc502a0dc1abf21b55e822ed84db8451a19e4'


def check():
    assert sha256(ARCHIVE.read_bytes()).hexdigest()==DIGEST
    with ZipFile(ARCHIVE) as z:
        files={name:z.read(name) for name in ('frames.jsonl','audit.json','SHA256SUMS')}
    for line in files['SHA256SUMS'].decode().splitlines():
        digest,name=line.split()
        assert sha256(files[name]).hexdigest()==digest
    previous_now,previous_time=core.now,core.time
    clock=[0]
    core.now=lambda:clock[0]
    core.time=SimpleNamespace(time=lambda:clock[0]/1000)
    summary=dict(records=0,trade_frames=0,actual_trade_rows=0,heartbeats=0,trade_acks=0,
                 visible_conflicts=0,recoveries=0,no_strategy_admission=True)
    prior=None
    try:
        for line in files['frames.jsonl'].splitlines():
            row=json.loads(line)
            summary['records']+=1
            assert row['seq']==summary['records']
            clock[0]=row['wall']
            event=row['event']
            if event=='start':
                o=Observation();sid=o.opened(lambda _:None);prior=None
                continue
            expected=row['state']
            if event=='end':
                o.closed(sid);assert o.capture(sid)['ready'] is False
                continue
            if event=='frame':
                frame=row['frame'];data=base64.b64decode(frame['raw'],validate=True)
                assert sha256(data).hexdigest()==frame['digest']
                text=gzip.decompress(data).decode() if data.startswith(b'\x1f\x8b') else data.decode()
                use=False
                if text=='Ping':
                    summary['heartbeats']+=1;use=True
                else:
                    obj=json.loads(text)
                    if obj.get('id')==core.TOPIC and not obj.get('data'):
                        summary['trade_acks']+=1;use=True
                    elif obj.get('dataType')==core.TOPIC:
                        summary['trade_frames']+=1;summary['actual_trade_rows']+=len(obj['data']);use=True
                if use:
                    # Exact original core parser. Do not call the foreground
                    # feed wrapper because the actual recording intentionally
                    # has no other eight K-line subscriptions/ACKs.
                    o.accept(data if frame['kind']=='binary' else text)
            assert o.trade_order.time==expected['trade_time']
            if expected['trade']=='equal-time conflict':
                assert o.trade_order.ambiguous
                item=o.item('price')
                assert item['state']=='stale' and item['reason']=='quote_order_ambiguity'
                if prior!='equal-time conflict':
                    summary['visible_conflicts']+=1
            elif expected['trade']=='quote only':
                item=o.item('price')
                assert not o.trade_order.ambiguous
                assert item['source']=='BingX WS' and item['state']=='live'
                assert 0<=clock[0]-item['time']<=DEFAULT.freshness
                if prior=='equal-time conflict':
                    summary['recoveries']+=1
            # The original collector cannot admit any of this price-only
            # recording as eight-period strategy-ready; no fake live status.
            assert o.capture(sid)['ready'] is False
            prior=expected['trade']
    finally:
        core.now,core.time=previous_now,previous_time
    actual=json.loads(files['audit.json'])
    assert summary['records']==actual['records']
    assert summary['visible_conflicts']==sum(s['trade_conflicts'] for s in actual['sessions'])
    assert summary['recoveries']==sum(s['recoveries'] for s in actual['sessions'])
    return summary


if __name__=='__main__':
    print(json.dumps(check(),indent=2))
