"""Actual public-data research only. No executable strategy, DB or live admission."""
from collections import OrderedDict, deque
import gzip
import io
import json
import threading
import time

import httpx
from websockets.sync.client import connect

from app.archive import boundary
from app.market import Invalid, STEPS, SYMBOL, number, timestamp
from closed_authority import BUDGET, GAP, MAX_READS, ClosedAuthority

WS = "wss://open-api-swap.bingx.com/swap-market"
TRADE = SYMBOL + "@trade"
REST = "https://open-api.bingx.com/openApi/swap/v3/quote/klines"


def wall():
    return time.time_ns() // 1000000


def mono():
    return time.monotonic_ns() // 1000000


def log(event, **fields):
    print(json.dumps(dict(event=event, utcMs=wall(), **fields), separators=(",", ":")), flush=True)


class QuoteWitness:
    """One read-only trade stream; no claim of completeness or K-line authority."""
    def __init__(self):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.ack = False
        self.last_ping = 0
        self.price = None
        self.trade_time = 0
        self.receipt = 0
        self.ambiguous = False
        self.count = 0
        self.duplicates = 0
        self.ids = OrderedDict()
        self.older = 0
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        started = mono()
        try:
            with connect(WS, open_timeout=12, close_timeout=2) as ws:
                ws.send(json.dumps(dict(id=TRADE, reqType="sub", dataType=TRADE)))
                while not self.stop.is_set():
                    if mono()-started > 20000 and not self.ack:
                        raise Invalid("ack timeout")
                    if mono()-(self.last_ping or started) > 25000:
                        raise Invalid("heartbeat timeout")
                    try:
                        raw = ws.recv(timeout=1)
                    except TimeoutError:
                        continue
                    if isinstance(raw, bytes):
                        if raw.startswith(b"\x1f\x8b"):
                            raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577)
                        if len(raw) > 1048576:
                            raise Invalid("frame bound")
                        raw = raw.decode()
                    if raw == "Ping":
                        ws.send("Pong")
                        with self.lock:
                            self.last_ping = mono()
                        continue
                    msg = json.loads(raw)
                    if type(msg.get("code")) is not int or msg["code"] != 0:
                        raise Invalid("response")
                    if msg.get("id") == TRADE and not msg.get("data"):
                        with self.lock:
                            if self.ack:
                                raise Invalid("duplicate ack")
                            self.ack = True
                        continue
                    if (not self.ack or msg.get("dataType") != TRADE
                            or not isinstance(msg.get("data"), list) or not msg["data"]):
                        raise Invalid("trade shape")
                    receipt = wall()
                    with self.lock:
                        for tick in msg["data"]:
                            self.accept_trade(tick, receipt)
        except Exception as exc:
            with self.lock:
                self.error = type(exc).__name__

    def accept_trade(self, tick, receipt):
        # Caller holds the witness lock. Duplicate replay cannot renew the price.
        if (tick["s"] != SYMBOL or not isinstance(tick["t"], str)
                or not tick["t"].isdigit() or len(tick["t"]) > 80):
            raise Invalid("trade identity")
        at = timestamp(tick["T"], receipt, 30000)
        price, qty = number(tick["p"]), number(tick["q"])
        record = (at, price, qty)
        previous = self.ids.get(tick["t"])
        if previous is not None:
            if previous != record:
                raise Invalid("conflicting trade identity")
            self.duplicates += 1
            return
        self.ids[tick["t"]] = record
        if len(self.ids) > 4096:
            self.ids.popitem(last=False)
        self.count += 1
        if at < self.trade_time:
            # Only the independently documented trade timestamp establishes
            # older observations. Never rewind or refresh the newest price.
            self.older += 1
        elif at == self.trade_time:
            if price != self.price:
                self.ambiguous = True
        else:
            self.trade_time, self.price = at, price
            self.receipt = receipt
            self.ambiguous = False

    def status(self):
        with self.lock:
            age = wall()-self.trade_time
            if (self.error or self.stop.is_set() or not self.ack or not self.last_ping
                    or mono()-self.last_ping > 25000 or self.ambiguous
                    or not -5000 <= age <= 11250
                    or not 0 <= wall()-self.receipt <= 11250):
                raise Invalid("quote unavailable")
            return dict(trade_time=self.trade_time, age_ms=age, messages=self.count,
                        older_trade_events=self.older,duplicates=self.duplicates)


class Reader:
    def __init__(self, client):
        self.client = client
        self.last = None
        self.requests = deque()

    def wait(self, delay, deadline):
        if mono()+max(0, delay)+10000 > deadline:
            raise Invalid("original response budget")
        if delay > 0:
            time.sleep(delay/1000)

    def pace(self, deadline):
        while self.requests and mono()-self.requests[0][1]>=BUDGET and wall()-self.requests[0][0]>=BUDGET:
            self.requests.popleft()
        if len(self.requests)>=MAX_READS:
            w,e=self.requests[0]
            self.wait(max(w+BUDGET-wall(), e+BUDGET-mono()),deadline)
        if self.last:
            w,e,r=self.last
            self.wait(max(w+GAP-wall(),e+GAP-mono(),r+1-wall()),deadline)
        self.wait(0,deadline)

    def page(self, period, end, deadline):
        self.pace(deadline)
        w,e=wall(),mono()
        if boundary(period,w)!=end:
            raise Invalid("crossed close before read")
        self.requests.append((w,e))
        # No retry, no fallback, actual start/end clocks and fixed host.
        response=self.client.get(REST,params=dict(symbol=SYMBOL,interval=period,limit=500,endTime=end-1))
        r,re=wall(),mono()
        self.last=(w,e,r)
        if (response.status_code!=200 or len(response.content)>262144
                or response.headers.get("x-ratelimit-requests-remain")=="0"
                or re-e>10000 or r-w>12000 or re>deadline or boundary(period,r)!=end):
            raise Invalid("REST response/boundary")
        obj=response.json()
        if type(obj.get("code")) is not int or obj["code"]!=0:
            raise Invalid("REST business response")
        return dict(requested=w,requestedElapsed=e,received=r,receivedElapsed=re,end=end,rows=obj["data"])

    def pair(self, period, deadline):
        self.pace(deadline)
        if period=="1m":
            phase=wall()%60000
            if phase<2000:
                self.wait(2000-phase,deadline)
            elif 60000-phase<=24000:
                self.wait(62000-phase,deadline)
        end=boundary(period,wall())
        first=self.page(period,end,deadline)
        second=self.page(period,end,deadline)
        return [first,second]


def run():
    phase=wall()%300000
    delay=2000-phase if phase<2000 else 302000-phase if 300000-phase<=95000 else 0
    if delay:
        time.sleep(delay/1000)
    quote=QuoteWitness()
    quote.thread.start()
    try:
        # Initial fixed 95s eight-period budget starts before network reads.
        o=ClosedAuthority(wall(),mono())
        log("start", mode="separate_closed_authority_research", initial_budget_ms=BUDGET,
            original_strict_live_admission=False)
        with httpx.Client(timeout=8,follow_redirects=False) as client:
            reader=Reader(client)
            deadline=o.start[1]+BUDGET
            for i in reversed(tuple(STEPS)):
                pair=reader.pair(i,deadline)
                o.update(i,pair,wall(),mono())
                log("paired",period=i,end=o.ends[i],attempts=len(reader.requests))
            for n in range(4):
                if n:
                    # A new closed bar invalidates the prior observation immediately.
                    target=o.ends["1m"]+60000
                    if wall()<target+2000:
                        time.sleep((target+2000-wall())/1000)
                    log("boundary_blocked",periods=o.missing(wall()),publish=False)
                    deadline=mono()+BUDGET
                    for i in list(o.missing(wall())):
                        pair=reader.pair(i,deadline)
                        o.update(i,pair,wall(),mono())
                        log("paired",period=i,end=o.ends[i],attempts=len(reader.requests))
                first=quote.status()
                result=o.assess(wall(),mono())
                last=quote.status()
                if (o.missing(wall()) or last["trade_time"]<first["trade_time"]
                        or last["messages"]<=0):
                    raise Invalid("observation expired during computation")
                log("observation",number=n+1,quote=last,**result)
        log("complete",observations=4,live_ready=False,publish=False)
    finally:
        quote.stop.set()
        quote.thread.join(timeout=4)


if __name__=="__main__":
    try:
        run()
    except Exception as exc:
        log("failed",error=type(exc).__name__,reason=str(exc)[:100] if isinstance(exc,Invalid) else "diagnostic failure",
            live_ready=False,publish=False)
        raise
