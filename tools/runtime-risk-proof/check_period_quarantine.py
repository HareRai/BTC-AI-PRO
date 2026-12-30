"""Synthetic rejection/isolation tests; no live evidence."""
import json
from app.archive import boundary
from app.market import STEPS
from phase8_period_quarantine import PeriodQuarantine, QUIET

BASE=1798600000000


def run():
    count=0
    for period in STEPS:
        q=PeriodQuarantine()
        opening=boundary(period,BASE)
        receipt=opening+1000
        row=dict(T=opening,o='100',h='101',l='99',c='100',v='10')
        assert q.on_row(period,row,receipt,1000) is None
        fault=q.on_row(period,row|dict(v='9.99'),receipt+1,1001)
        assert fault['period']==period and fault['repair_after']==max(opening+STEPS[period],receipt+1+QUIET)
        # A previously observed non-decreasing value never resolves the issue.
        assert q.on_row(period,row|dict(v='11'),receipt+2,1002) is None
        assert len(q.snapshot()['unresolved'])==1
        # Independent closed history can be read before quiet, but it cannot
        # release the quarantine; neither a different period nor missing row.
        bar=dict(time=opening,end=opening+STEPS[period],closed=True)
        records=[(None,json.dumps(bar))]
        deadline=fault['repair_after']; elapsed=1001+QUIET
        early=[dict(requested=deadline-1,requestedElapsed=elapsed-1)]*2
        assert q.confirmed(period,early,records,deadline,elapsed)==[]
        clean=[dict(requested=deadline,requestedElapsed=elapsed),
               dict(requested=deadline+3500,requestedElapsed=elapsed+3500)]
        assert q.confirmed(period,clean,[],deadline+4000,elapsed+4000)==[]
        other=next(i for i in STEPS if i!=period)
        assert q.confirmed(other,clean,records,deadline+4000,elapsed+4000)==[]
        assert len(q.confirmed(period,clean,records,deadline+4000,elapsed+4000))==1
        assert not q.snapshot()['unresolved'] and q.snapshot()['recovered']==1
        assert not q.snapshot()['publish'] and not q.snapshot()['original_live_ready']
        count+=1
    # Overlapping faults in distinct intervals cannot clear each other.
    q=PeriodQuarantine()
    for p in ('1m','30m','1w'):
        t=boundary(p,BASE)
        row=dict(T=t,o='100',h='101',l='99',c='100',v='10')
        q.on_row(p,row,BASE,1000)
        q.on_row(p,row|dict(v='9'),BASE+1,1001)
    for f in q.snapshot()['unresolved']:
        assert f['repair_after']>=f['opening']+STEPS[f['period']]
    assert len(q.snapshot()['unresolved'])==3
    print(json.dumps(dict(synthetic_periods=count, simultaneous_incidents=3, publish=False)))


if __name__=='__main__':
    run()

# Protocol isolation, actual strict quote witness is tested with synthetic inputs.
from phase8_period_isolation_online import Book, ALL_TOPICS
from phase8_quote_frame_recovery import raw_record, TRADE, PRICE
from app.market import SYMBOL

b=Book(BASE,1000)
for topic in ALL_TOPICS:
    b.advance(BASE,1000,raw_record(json.dumps(dict(code=0,id=topic))))
b.advance(BASE,1000,raw_record('Ping'))
def send(topic,data,w=BASE,e=1000):
    return b.advance(w,e,raw_record(json.dumps(dict(code=0,dataType=topic,s=SYMBOL,data=data))))
send(TRADE,[dict(s=SYMBOL,t='1',T=BASE,p='100',q='1')])
send(PRICE,dict(s=SYMBOL,e='lastPriceUpdate',E=BASE,c='100'))
assert b.state(BASE,1000)['quote_witness']
for period in STEPS:
    t=boundary(period,BASE)
    row=dict(T=t,o='100',h='101',l='99',c='100',v='10')
    send(SYMBOL+'@kline_'+period,[row])
    assert send(SYMBOL+'@kline_'+period,[row|dict(v='9')])
assert len(b.state(BASE,1000)['shadow']['unresolved'])==8
assert b.state(BASE,1000)['quote_witness']
assert not b.state(BASE,1000)['live_ready'] and not b.state(BASE,1000)['publish']
send(TRADE,[dict(s=SYMBOL,t='2',T=BASE,p='101',q='1')])
assert not b.state(BASE,1000)['quote_witness']
assert b.state(BASE,1000)['quote_epoch']==1
send(TRADE,[dict(s=SYMBOL,t='3',T=BASE+1,p='101',q='1')],BASE+1,1001)
assert b.state(BASE+1,1001)['quote_witness']
assert len(b.state(BASE+1,1001)['shadow']['unresolved'])==8
print('PERIOD_PROTOCOL_ISOLATION_SYNTHETIC_PASS')
