"""Public two-channel diagnostic; never used for live admission or publication."""
from collections import Counter, OrderedDict
import gzip
import io
import json
import sys
import time

from websockets.sync.client import connect

from app.market import Invalid, SYMBOL, number, timestamp
from app.strategy.config import DEFAULT as STRATEGY
from closed_authority_online import WS, TRADE, log, mono, wall

PRICE=SYMBOL+"@lastPrice"
TOPICS=(TRADE,PRICE)
DURATION=300000


class Orders:
    def __init__(self, report=log):
        self.report=report
        self.trade_time=0
        self.trade_prices={}
        self.direct_time=0
        self.direct_prices={}
        self.ids=OrderedDict()
        self.stats=Counter()

    def trade(self,row,receipt):
        if (row.get("s")!=SYMBOL or not isinstance(row.get("t"),str)
                or not row["t"].isdigit() or len(row["t"])>80):
            raise Invalid("trade identity")
        t=timestamp(row["T"],receipt,30000)
        p,q=number(row["p"]),number(row["q"])
        ident=row["t"]
        record=(t,p,q)
        if ident in self.ids:
            if self.ids[ident]!=record:
                raise Invalid("conflicting trade ID")
            self.stats["trade_duplicates"]+=1
            return
        self.ids[ident]=record
        if len(self.ids)>4096:
            self.ids.popitem(last=False)
        self.stats["trades"]+=1
        if t<self.trade_time:
            self.stats["older_trade_event"]+=1
            return
        if t>self.trade_time:
            self.trade_time=t
            self.trade_prices={}
        if p in self.trade_prices:
            return
        if len(self.trade_prices)>=64:
            raise Invalid("equal-time group bound")
        if self.trade_prices:
            self.stats["trade_equal_time_different_price"]+=1
            if self.stats["trade_equal_time_different_price"]<=12:
                prior=next(iter(self.trade_prices.values()))
                self.report("trade_same_timestamp_distinct_price",trade_time=t,
                    prior=prior,current=dict(id=ident,price=str(p),receipt=receipt),
                    direct_time=self.direct_time,direct_prices=list(map(str,self.direct_prices)))
        self.trade_prices[p]=dict(id=ident,price=str(p),receipt=receipt)

    def direct(self,row,receipt):
        if row.get("s")!=SYMBOL or row.get("e")!="lastPriceUpdate":
            raise Invalid("latest price identity")
        t=timestamp(row["E"],receipt,30000)
        p=number(row["c"])
        self.stats["price_updates"]+=1
        if t<self.direct_time:
            self.stats["older_price_update"]+=1
            if self.stats["older_price_update"]<=12:
                self.report("latest_price_time_regression",prior_update=self.direct_time,
                    update_time=t,price=str(p),receipt=receipt)
            return
        if t>self.direct_time:
            self.direct_time=t
            self.direct_prices={}
        if p in self.direct_prices:
            return
        if len(self.direct_prices)>=64:
            raise Invalid("price update group bound")
        if self.direct_prices:
            self.stats["price_equal_time_different_price"]+=1
            if self.stats["price_equal_time_different_price"]<=12:
                self.report("latest_price_same_time_distinct_price",update_time=t,
                            prior_prices=list(map(str,self.direct_prices)),price=str(p),receipt=receipt)
        self.direct_prices[p]=receipt

    def sample(self,at):
        trade_age=at-self.trade_time
        update_age=at-self.direct_time
        trade_ready=len(self.trade_prices)==1 and 0<=trade_age<=STRATEGY.freshness
        direct_ready=len(self.direct_prices)==1 and 0<=update_age<=STRATEGY.freshness
        intersection=bool(self.trade_prices.keys() & self.direct_prices.keys())
        if len(self.trade_prices)>1:
            self.stats["trade_ambiguous_samples"]+=1
        if len(self.direct_prices)>1:
            self.stats["direct_ambiguous_samples"]+=1
        if not trade_ready:
            self.stats["trade_unavailable_samples"]+=1
        if not direct_ready:
            self.stats["direct_unavailable_samples"]+=1
        if intersection:
            self.stats["price_set_intersection_samples"]+=1
        # Intersection is descriptive only; E and T identify different events.
        return dict(trade_time=self.trade_time,trade_age_ms=trade_age,
            trade_prices=list(map(str,self.trade_prices)),trade_unambiguous_fresh=trade_ready,
            latest_price_update_time=self.direct_time,latest_price_update_age_ms=update_age,
            latest_price_values=list(map(str,self.direct_prices)),latest_price_unambiguous_fresh=direct_ready,
            observed_price_intersection=intersection,admission=False,publish=False)


def run():
    book=Orders()
    acks=set()
    last_ping=0
    started=mono()
    deadline=started+DURATION
    due=started+1000
    samples=0
    log("start",topics=TOPICS,duration_ms=DURATION,admission=False,publish=False)
    try:
        with connect(WS,open_timeout=12,close_timeout=2) as ws:
            for topic in TOPICS:
                ws.send(json.dumps(dict(id=topic,reqType="sub",dataType=topic)))
            while mono()<deadline:
                elapsed=mono()
                if elapsed-started>20000 and set(TOPICS)!=acks:
                    raise Invalid("subscription timeout")
                if elapsed-(last_ping or started)>25000:
                    raise Invalid("heartbeat timeout")
                if elapsed>=due:
                    # Track actual ambiguity vs unavailable; never promote a
                    # newer direct E into a trade T or assert a cross-channel order.
                    log("sample",number=samples+1,acks=len(acks),
                        heartbeat_age_ms=elapsed-last_ping if last_ping else None,
                        **book.sample(wall()))
                    samples+=1
                    due+=1000
                try:
                    raw=ws.recv(timeout=0.25)
                except TimeoutError:
                    continue
                receipt=wall()
                if isinstance(raw,bytes):
                    if raw.startswith(b"\x1f\x8b"):
                        raw=gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577)
                    if len(raw)>1048576:
                        raise Invalid("frame bound")
                    raw=raw.decode()
                if raw=="Ping":
                    ws.send("Pong")
                    last_ping=mono()
                    book.stats["heartbeat"]+=1
                    continue
                msg=json.loads(raw)
                if type(msg.get("code")) is not int or msg["code"]!=0:
                    raise Invalid("business response")
                topic=msg.get("id")
                if topic is not None and not msg.get("data"):
                    if topic not in TOPICS or topic in acks:
                        raise Invalid("ack identity")
                    acks.add(topic)
                    continue
                topic=msg.get("dataType")
                if topic not in acks:
                    raise Invalid("unacknowledged channel")
                if topic==TRADE:
                    if not isinstance(msg.get("data"),list) or not msg["data"]:
                        raise Invalid("trade shape")
                    for row in msg["data"]:
                        book.trade(row,receipt)
                else:
                    if not isinstance(msg.get("data"),dict):
                        raise Invalid("lastPrice shape")
                    book.direct(msg["data"],receipt)
        if not book.stats["trades"] or not book.stats["price_updates"] or len(acks)!=2 or not last_ping:
            raise Invalid("incomplete two-channel observation")
        log("diagnostic_complete",samples=samples,counts=dict(book.stats),
            admission=False,publish=False,conclusion="no ordering proof from different timestamps")
    except Exception as exc:
        log("diagnostic_failed",error=type(exc).__name__,
            reason=str(exc)[:100] if isinstance(exc,Invalid) else "transport/parser failure",
            samples=samples,acks=len(acks),counts=dict(book.stats),
            admission=False,publish=False)
        raise


def selftest():
    stamps=[]
    book=Orders(lambda event,**kw:stamps.append((event,kw)))
    t=1798587600000
    a=dict(s=SYMBOL,T=t,t="123456789012345678901",p="42000",q="0.001")
    book.trade(a,t+100)
    book.trade(a,t+150)
    book.trade(dict(a,t="2",p="42001"),t+200)
    book.direct(dict(s=SYMBOL,e="lastPriceUpdate",E=t+100,c="42001"),t+200)
    r=book.sample(t+250)
    assert not r["trade_unambiguous_fresh"] and r["latest_price_unambiguous_fresh"]
    assert r["observed_price_intersection"] and not r["admission"] and not r["publish"]
    assert stamps[0][0]=="trade_same_timestamp_distinct_price"
    book.direct(dict(s=SYMBOL,e="lastPriceUpdate",E=t+100,c="42002"),t+250)
    assert not book.sample(t+300)["latest_price_unambiguous_fresh"]
    book.trade(dict(a,t="3",T=t+300,p="42002"),t+400)
    assert book.sample(t+500)["trade_unambiguous_fresh"]
    try:
        book.trade(dict(a,p="1"),t+500)
    except Invalid:
        pass
    else:
        raise AssertionError("conflicting ID accepted")
    print("QUOTE_ORDER_SYNTHETIC_PASS; cross-channel price agreement is not event-order proof")


if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:
        selftest()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("unexpected arguments")
