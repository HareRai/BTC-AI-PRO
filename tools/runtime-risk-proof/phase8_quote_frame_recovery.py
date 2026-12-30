"""Bounded public-frame evidence and fail-closed quote recovery research.

Not live admission: never generates a strategy or promotes lastPrice.E into
trade.T. Records actual application frames (including their binary encoding),
receipt clocks, every changing quote state, and controlled session boundaries.
"""
from base64 import b64decode, b64encode
from hashlib import sha256
import gzip
import io
import json
from pathlib import Path
import sys
import time

from websockets.sync.client import connect

from app.market import Invalid, SYMBOL, number, timestamp
WS = "wss://open-api-swap.bingx.com/swap-market"
TRADE, PRICE = SYMBOL + "@trade", SYMBOL + "@lastPrice"
TOPICS = (TRADE, PRICE)


def wall():
    return time.time_ns() // 1000000


def mono():
    return time.monotonic_ns() // 1000000

FRAME_MAX = 1048576
FILE_MAX = 64 * 1024 * 1024
CLOCK_SKEW = 500
HEARTBEAT = 25000
ACK = 20000
FRESH = 10000  # CI verifies equality with original strategy freshness
MAX_IDS = 200000


def raw_record(raw):
    if isinstance(raw, str):
        data = raw.encode('utf-8')
        kind = 'text'
    elif isinstance(raw, bytes):
        data = raw
        kind = 'binary'
    else:
        raise Invalid('frame type')
    if len(data) > FRAME_MAX:
        raise Invalid('frame bound')
    return dict(kind=kind, raw=b64encode(data).decode('ascii'), digest=sha256(data).hexdigest())


def decode(record):
    data = b64decode(record['raw'], validate=True)
    if len(data) > FRAME_MAX or sha256(data).hexdigest() != record['digest']:
        raise Invalid('frame integrity')
    if record['kind'] not in ('text', 'binary'):
        raise Invalid('frame type')
    if record['kind'] == 'binary' and data.startswith(b'\x1f\x8b'):
        data = gzip.GzipFile(fileobj=io.BytesIO(data)).read(FRAME_MAX + 1)
    if len(data) > FRAME_MAX:
        raise Invalid('decoded frame bound')
    return data.decode('utf-8')


class Evidence:
    def __init__(self, path, *, max_bytes=FILE_MAX):
        self.out = path.open('x', encoding='utf-8')
        self.size = 0
        self.seq = 0
        self.max_bytes = max_bytes

    def write(self, event, w, e, **fields):
        self.seq += 1
        row = dict(seq=self.seq, event=event, wall=w, elapsed=e, **fields)
        line = json.dumps(row, separators=(',', ':'), ensure_ascii=True) + '\n'
        self.size += len(line)
        if self.size > self.max_bytes:
            raise Invalid('evidence size bound')
        self.out.write(line)
        self.out.flush()


class Gate:
    """Session-local witness. Missing or conflicted quote denies the witness.

    A later *trade T* may restore quote availability, never retroactively
    validate the blocked interval. Transport/clock/identity faults are latched
    until a new session. The lastPrice witness is reported independently.
    """
    def __init__(self, sid, w, e):
        self.sid, self.start = sid, (w, e)
        self.previous = (w, e)
        self.acks = set()
        self.ping = None
        self.error = None
        self.rev = 0
        self.last_trade = self.last_direct = 0
        self.trade_prices, self.direct_prices = set(), set()
        self.ids = {}
        self.trade_receipt = self.direct_receipt = None

    def clock(self, w, e):
        if (type(w) is not int or type(e) is not int or w < self.previous[0]
                or e < self.previous[1] or abs((w-self.start[0])-(e-self.start[1])) > CLOCK_SKEW):
            self.error = 'clock'
        self.previous = (w, e)

    def advance(self, w, e, record=None):
        self.rev += 1
        self.clock(w, e)
        if self.error:
            return self.state(w, e)
        if len(self.acks) != 2 and e-self.start[1] > ACK:
            self.error = 'ack timeout'
        elif e-(self.ping if self.ping is not None else self.start[1]) > HEARTBEAT:
            self.error = 'heartbeat timeout'
        if self.error or record is None:
            return self.state(w, e)
        try:
            raw = decode(record)
            if raw == 'Ping':
                self.ping = e
            else:
                msg = json.loads(raw)
                if not isinstance(msg, dict) or type(msg.get('code')) is not int or msg['code'] != 0:
                    raise Invalid('business response')
                if msg.get('id') is not None and not msg.get('data'):
                    topic = msg['id']
                    if topic not in TOPICS or topic in self.acks:
                        raise Invalid('ack identity')
                    self.acks.add(topic)
                else:
                    topic = msg.get('dataType')
                    if topic not in self.acks:
                        raise Invalid('unacknowledged topic')
                    if topic == TRADE:
                        if not isinstance(msg.get('data'), list) or not msg['data']:
                            raise Invalid('trade shape')
                        for row in msg['data']:
                            if (row.get('s') != SYMBOL or not isinstance(row.get('t'), str)
                                    or not row['t'].isdigit() or len(row['t']) > 80):
                                raise Invalid('trade identity')
                            stamp, p, q = timestamp(row['T'], w, 30000), number(row['p']), number(row['q'])
                            key = row['t']
                            value = (stamp, p, q)
                            if key in self.ids:
                                if self.ids[key] != value:
                                    raise Invalid('conflicting trade ID')
                                continue
                            if len(self.ids) >= MAX_IDS:
                                raise Invalid('trade ID bound')
                            self.ids[key] = value
                            if stamp > self.last_trade:
                                self.last_trade, self.trade_prices = stamp, {p}
                                self.trade_receipt = (w, e)
                            elif stamp == self.last_trade:
                                self.trade_prices.add(p)
                    elif topic == PRICE:
                        if not isinstance(msg.get('data'), dict):
                            raise Invalid('price shape')
                        row = msg['data']
                        if row.get('s') != SYMBOL or row.get('e') != 'lastPriceUpdate':
                            raise Invalid('price identity')
                        stamp, p = timestamp(row['E'], w, 30000), number(row['c'])
                        if stamp > self.last_direct:
                            self.last_direct, self.direct_prices = stamp, {p}
                            self.direct_receipt = (w, e)
                        elif stamp == self.last_direct:
                            self.direct_prices.add(p)
        except (ValueError, TypeError, KeyError, AttributeError, OSError, EOFError) as exc:
            self.error = str(exc)[:80] if isinstance(exc, Invalid) else type(exc).__name__
        return self.state(w, e)

    def reason(self, w, e, stamp, prices, receipt):
        if self.error:
            return 'fault:' + self.error
        if len(self.acks) != 2:
            return 'awaiting ack'
        if self.ping is None:
            return 'awaiting heartbeat'
        if len(prices) > 1:
            return 'equal-time conflict'
        if not receipt or len(prices) != 1:
            return 'awaiting quote'
        if not (0 <= w-stamp <= FRESH and 0 <= w-receipt[0] <= FRESH
                and 0 <= e-receipt[1] <= FRESH and stamp <= receipt[0]):
            return 'stale/future quote'
        return 'quote only'

    def state(self, w, e):
        trade = self.reason(w, e, self.last_trade, self.trade_prices, self.trade_receipt)
        direct = self.reason(w, e, self.last_direct, self.direct_prices, self.direct_receipt)
        return dict(session=self.sid, revision=self.rev, acks=len(self.acks), trade=trade,
                    direct=direct, trade_time=self.last_trade, direct_time=self.last_direct,
                    admission=False, publish=False)

    def terminate(self, w, e, reason):
        self.rev += 1
        self.clock(w, e)
        self.error = self.error or reason
        return self.state(w, e)


class Auditor:
    """Independent replay: derive maximal event-time sets and receipt
    provenance from unique trades. Never resolves same-time prices by arrival.
    Valid transcripts must agree at every frame and timeout, not just samples.
    """
    def __init__(self, sid, w, e):
        self.sid = sid
        self.origin = (w, e)
        self.prev = (w, e)
        self.ack = set()
        self.heartbeat = None
        self.events = {TRADE: (0, set(), None), PRICE: (0, set(), None)}
        self.ids = {}  # all IDs in this bounded experiment; no eviction
        self.rev = 0
        self.fault = None
        self.same_time_distinct = {TRADE: 0, PRICE: 0}

    def step(self, row):
        w, e = row['wall'], row['elapsed']
        self.rev += 1
        if w < self.prev[0] or e < self.prev[1] or abs(w-self.origin[0]-e+self.origin[1]) > CLOCK_SKEW:
            self.fault = 'clock'
        self.prev = (w, e)
        if row['event'] == 'end':
            self.fault = self.fault or row['reason']
        elif not self.fault:
            if len(self.ack) != 2 and e-self.origin[1] > ACK:
                self.fault = 'ack timeout'
            elif e-(self.heartbeat if self.heartbeat is not None else self.origin[1]) > HEARTBEAT:
                self.fault = 'heartbeat timeout'
            elif row['event'] == 'frame':
                raw = decode(row['frame'])
                if raw == 'Ping':
                    self.heartbeat = e
                else:
                    obj = json.loads(raw)
                    if not isinstance(obj, dict) or type(obj.get('code')) is not int or obj['code'] != 0:
                        raise Invalid('bad replay response')
                    if obj.get('id') is not None and not obj.get('data'):
                        k = obj['id']
                        if k not in TOPICS or k in self.ack:
                            raise Invalid('bad replay ack')
                        self.ack.add(k)
                    else:
                        k = obj.get('dataType')
                        if k not in self.ack:
                            raise Invalid('bad replay topic')
                        data = obj['data']
                        if k == TRADE and (not isinstance(data, list) or not data):
                            raise Invalid('bad replay trade list')
                        if k == PRICE and not isinstance(data, dict):
                            raise Invalid('bad replay price object')
                        for item in data if k == TRADE else [data]:
                            if item['s'] != SYMBOL:
                                raise Invalid('wrong replay symbol')
                            if k == TRADE:
                                stamp = timestamp(item['T'], w, 30000)
                                p, qty = number(item['p']), number(item['q'])
                                ident = item['t']
                                if not isinstance(ident, str) or not ident.isdigit() or len(ident) > 80:
                                    raise Invalid('bad replay trade ID')
                                record = (stamp, p, qty)
                                if ident in self.ids:
                                    if self.ids[ident] != record:
                                        raise Invalid('replay conflicting trade ID')
                                    continue
                                if len(self.ids) >= MAX_IDS:
                                    raise Invalid('replay trade ID bound')
                                self.ids[ident] = record
                            else:
                                if item['e'] != 'lastPriceUpdate':
                                    raise Invalid('bad replay price identity')
                                stamp, p = timestamp(item['E'], w, 30000), number(item['c'])
                            last, prices, receipt = self.events[k]
                            if stamp > last:
                                self.events[k] = (stamp, {p}, (w, e))
                            elif stamp == last:
                                if prices and p not in prices:
                                    self.same_time_distinct[k] += 1
                                prices.add(p)

        def status(k):
            t, prices, receipt = self.events[k]
            if self.fault:
                return 'fault:' + self.fault
            if len(self.ack) < 2:
                return 'awaiting ack'
            if self.heartbeat is None:
                return 'awaiting heartbeat'
            if len(prices) > 1:
                return 'equal-time conflict'
            if receipt is None or not prices:
                return 'awaiting quote'
            if t > receipt[0] or min(w-t, w-receipt[0], e-receipt[1]) < 0 or max(w-t, w-receipt[0], e-receipt[1]) > FRESH:
                return 'stale/future quote'
            return 'quote only'
        return dict(session=self.sid, revision=self.rev, acks=len(self.ack), trade=status(TRADE),
                    direct=status(PRICE), trade_time=self.events[TRADE][0],
                    direct_time=self.events[PRICE][0], admission=False, publish=False)


def observe(out, sid, duration, controlled=False):
    w, e = wall(), mono()
    gate = Gate(sid, w, e)
    out.write('start', w, e, session=sid, duration=duration, controlled=controlled)
    deadline = e + duration
    reason = 'transport fault'
    try:
        with connect(WS, open_timeout=12, close_timeout=2, max_size=FRAME_MAX) as ws:
            for topic in TOPICS:
                ws.send(json.dumps(dict(id=topic, reqType='sub', dataType=topic)))
            while mono() < deadline:
                try:
                    raw = ws.recv(timeout=0.25)
                except TimeoutError:
                    w, e = wall(), mono()
                    state = gate.advance(w, e)
                    out.write('tick', w, e, state=state)
                else:
                    w, e = wall(), mono()
                    frame = raw_record(raw)
                    state = gate.advance(w, e, frame)
                    out.write('frame', w, e, frame=frame, state=state)
                    if raw == 'Ping' or raw == b'Ping' or decode(frame) == 'Ping':
                        ws.send('Pong')
                if gate.error:
                    raise Invalid(gate.error)
            reason = 'controlled close' if controlled else 'scheduled stop'
    finally:
        w, e = wall(), mono()
        out.write('end', w, e, reason=reason, state=gate.terminate(w, e, reason))


def audit(path):
    report = []
    oracle = None
    seq = 0
    for line in path.open(encoding='utf-8'):
        row = json.loads(line)
        seq += 1
        if row['seq'] != seq:
            raise Invalid('transcript sequence')
        w, e = row['wall'], row['elapsed']
        if row['event'] == 'start':
            if oracle is not None or row['session'] != len(report)+1:
                raise Invalid('session boundary')
            oracle = Auditor(row['session'], w, e)
            summary = dict(session=row['session'], frames=0, ticks=0, trade_conflicts=0,
                           direct_conflicts=0, recoveries=0, first_quote_ms=None,
                           first_direct_ms=None, max_trade_conflict_ms=0, max_observation_gap_ms=0, duration=row['duration'])
            prior = None
            conflict = None
            continue
        if oracle is None or row['event'] not in ('frame', 'tick', 'end'):
            raise Invalid('session event')
        gap = e-oracle.prev[1]
        if row['event'] != 'end' and prior is not None:
            summary['max_observation_gap_ms'] = max(summary['max_observation_gap_ms'], gap)
        predicted = oracle.step(row)
        if predicted != row['state']:
            raise Invalid('independent frame replay mismatch at ' + str(seq))
        if row['event'] == 'end':
            if (e-oracle.origin[1] < summary['duration'] or row['reason'] not in ('controlled close', 'scheduled stop')
                    or predicted['trade'] != 'fault:' + row['reason'] or predicted['direct'] != 'fault:' + row['reason']):
                raise Invalid('incomplete or faulted capture')
            if summary['first_quote_ms'] is None or summary['first_direct_ms'] is None:
                raise Invalid('never obtained both quote witnesses')
            summary['actual_duration_ms'] = e-oracle.origin[1]
            summary['trade_ids'] = len(oracle.ids)
            summary['same_time_distinct_trade_events'] = oracle.same_time_distinct[TRADE]
            summary['same_time_distinct_direct_events'] = oracle.same_time_distinct[PRICE]
            summary['unresolved_conflict_at_end'] = conflict is not None
            report.append(summary)
            oracle = None
            continue
        summary['frames' if row['event'] == 'frame' else 'ticks'] += 1
        if predicted['trade'] == 'quote only' and summary['first_quote_ms'] is None:
            summary['first_quote_ms'] = e-oracle.origin[1]
        if predicted['direct'] == 'quote only' and summary['first_direct_ms'] is None:
            summary['first_direct_ms'] = e-oracle.origin[1]
        if predicted['trade'] == 'equal-time conflict' and (prior is None or prior['trade'] != 'equal-time conflict'):
            summary['trade_conflicts'] += 1
            conflict = (e, predicted['trade_time'])
        if predicted['direct'] == 'equal-time conflict' and (prior is None or prior['direct'] != 'equal-time conflict'):
            summary['direct_conflicts'] += 1
        if conflict is not None and predicted['trade'] == 'quote only':
            if predicted['trade_time'] <= conflict[1]:
                raise Invalid('same-time recovery')
            summary['recoveries'] += 1
            summary['max_trade_conflict_ms'] = max(summary['max_trade_conflict_ms'], e-conflict[0])
            conflict = None
        prior = predicted
    if oracle is not None or not report:
        raise Invalid('truncated transcript')
    return dict(records=seq, sessions=report, all_frame_replay_agreed=True, admission=False, publish=False)


if __name__ == '__main__':
    mode, filename = sys.argv[1:]
    path = Path(filename)
    if mode == 'audit':
        print(json.dumps(audit(path), indent=2))
    elif mode == 'capture':
        out = Evidence(path)
        try:
            observe(out, 1, 300000, controlled=True)
            time.sleep(2)  # original reconnect initial backoff, not an extended deadline
            observe(out, 2, 60000)
        finally:
            out.out.close()
    else:
        raise SystemExit('unexpected mode')
