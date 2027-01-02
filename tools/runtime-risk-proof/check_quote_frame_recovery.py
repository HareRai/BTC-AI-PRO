"""Synthetic regression only, not public evidence."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.market import Invalid, SYMBOL
from phase8_quote_frame_recovery import Gate, Auditor, Evidence, audit, raw_record, TRADE, PRICE, FRESH

W = 1798592400000
E = 100000


def frame(k, data):
    return raw_record(gzip.compress(json.dumps(dict(code=0, dataType=k, data=data)).encode()))


def ack(k):
    return raw_record(json.dumps(dict(code=0, id=k)))


def trade(t, p='48055.0', ident='1'):
    return frame(TRADE, [dict(s=SYMBOL, T=t, t=ident, p=p, q='0.001')])


def price(t, p='48055.0'):
    return frame(PRICE, dict(s=SYMBOL, E=t, e='lastPriceUpdate', c=p))


def run():
    a = Gate(1, W, E)
    b = Auditor(1, W, E)
    def step(n, record=None):
        state = a.advance(W+n, E+n, record)
        row = dict(event='tick' if record is None else 'frame', wall=W+n, elapsed=E+n)
        if record is not None:
            row['frame'] = record
        assert b.step(row) == state
        assert not state['admission'] and not state['publish']
        return state
    assert step(10, ack(TRADE))['trade'] == 'awaiting ack'
    step(20, ack(PRICE))
    assert step(30, trade(W))['trade'] == 'awaiting heartbeat'
    assert step(40, raw_record('Ping'))['trade'] == 'quote only'
    assert step(50, price(W+45))['direct'] == 'quote only'
    assert step(60, trade(W, '48054.0', '2'))['trade'] == 'equal-time conflict'
    assert step(70, price(W+65, '48054.0'))['trade'] == 'equal-time conflict'
    assert step(80, trade(W-1, '48053.0', '3'))['trade'] == 'equal-time conflict'
    assert step(90, trade(W, '48055.0', '1'))['trade'] == 'equal-time conflict'
    s = step(100, trade(W+99, '48053.0', '4'))
    assert s['trade'] == 'quote only' and s['trade_time'] == W+99
    assert step(110, price(W+65, '48053.0'))['direct'] == 'equal-time conflict'
    assert step(120, price(W+119, '48053.0'))['direct'] == 'quote only'
    assert step(FRESH+100, trade(W+99, '48053.0', '4'))['trade'] == 'stale/future quote'
    assert step(FRESH+200, trade(W+FRESH+201, '48053.0', '5'))['trade'] == 'stale/future quote'
    assert step(FRESH+202)['trade'] == 'stale/future quote'
    assert step(FRESH+203, trade(W+FRESH+202,'48054.0','6'))['trade'] == 'quote only'
    # No old-session quote may acquire a new connection.
    assert a.terminate(W+FRESH+203,E+FRESH+203,'controlled close')['trade'] == 'fault:controlled close'
    fresh = Gate(2,W+FRESH+204,E+FRESH+204)
    assert fresh.advance(W+FRESH+205,E+FRESH+205)['trade'] == 'awaiting ack'
    assert fresh.advance(W+FRESH+206,E+FRESH+206,trade(W+FRESH+205))['trade'] == 'fault:unacknowledged topic'
    # Faults cannot be lifted by a subsequently valid frame.
    assert fresh.advance(W+FRESH+207,E+FRESH+207,ack(TRADE))['trade'] == 'fault:unacknowledged topic'
    skew = Gate(1,W,E)
    assert skew.advance(W+800,E+1)['trade'] == 'fault:clock'
    dup = Gate(1,W,E)
    dup.advance(W+1,E+1,ack(TRADE))
    dup.advance(W+2,E+2,trade(W))
    assert dup.advance(W+3,E+3,trade(W,'48054.0'))['trade'] == 'fault:conflicting trade ID'
    dead = Gate(1,W,E)
    assert dead.advance(W+20001,E+20001)['trade'] == 'fault:ack timeout'
    hb = Gate(1,W,E)
    hb.advance(W+1,E+1,ack(TRADE)); hb.advance(W+2,E+2,ack(PRICE))
    assert hb.advance(W+25001,E+25001)['trade'] == 'fault:heartbeat timeout'

    with TemporaryDirectory() as td:
        p = Path(td)/'capture.jsonl'
        out = Evidence(p)
        gate = Gate(1,W,E)
        out.write('start',W,E,session=1,duration=600,controlled=False)
        for n,r in [(1,ack(TRADE)),(2,ack(PRICE)),(3,raw_record('Ping')),(4,trade(W+3)),
                    (5,price(W+4)),(6,trade(W+3,'48050','2')),(8,trade(W+7,'48055','3'))]:
            out.write('frame',W+n,E+n,frame=r,state=gate.advance(W+n,E+n,r))
        out.write('end',W+600,E+600,reason='scheduled stop',state=gate.terminate(W+600,E+600,'scheduled stop'))
        out.out.close()
        result = audit(p)
        assert result['all_frame_replay_agreed'] and result['sessions'][0]['recoveries'] == 1
        rows = [json.loads(line) for line in p.read_text().splitlines()]
        rows[6]['state']['trade'] = 'quote only'
        p.write_text('\n'.join(map(json.dumps,rows))+'\n')
        try:
            audit(p)
        except Invalid:
            pass
        else:
            raise AssertionError('tampered conflict accepted')
    print('QUOTE_FRAME_RECOVERY_SYNTHETIC_PASS')


if __name__ == '__main__':
    run()
