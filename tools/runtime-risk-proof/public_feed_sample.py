"""Bounded independent BingX public feed diagnostic; never strategy admission.
Records only public timing/volume anomaly metadata. No account, paid API,
automatic retry, order, or use of these observations as trading inputs.
Supply an output path; the sample is a new observation, not reproducible prices.
"""
import gzip,json,time,collections,decimal,sys
from websockets.sync.client import connect
from pathlib import Path
out=Path(sys.argv[1])
topics=['BTC-USDT@trade']+['BTC-USDT@kline_'+x for x in ('1m','5m','15m','30m','1h','4h','1d','1w')]
acks=set();counts=collections.Counter();old={};drops=[];early=[];trade_ahead=[];trade_ages=[];error=None
start=time.monotonic()
try:
  with connect('wss://open-api-swap.bingx.com/swap-market',open_timeout=12,close_timeout=2,max_size=1048576) as ws:
    for t in topics:ws.send(json.dumps(dict(id=t,dataType=t,reqType='sub')))
    while time.monotonic()-start<90:
      try: raw=ws.recv(timeout=2)
      except TimeoutError:continue
      at=time.time_ns()//1000000
      if isinstance(raw,bytes):raw=gzip.decompress(raw).decode() if raw.startswith(b'\x1f\x8b') else raw.decode()
      if raw=='Ping':ws.send('Pong');counts['Ping']+=1;continue
      m=json.loads(raw)
      if m.get('id') in topics and not m.get('data') and m.get('code')==0:acks.add(m['id']);continue
      topic=m.get('dataType')
      if topic not in acks or m.get('code')!=0:continue
      for r in m['data']:
        counts[topic]+=1;t=r['T']
        if type(t)!=int:raise ValueError('timestamp')
        if topic.endswith('@trade'):
          if r['s']!='BTC-USDT':raise ValueError('symbol')
          trade_ages.append(at-t)
          if t>at:trade_ahead.append({'received':at,'T':t,'ahead':t-at})
        else:
          if m['s']!='BTC-USDT':raise ValueError('symbol')
          v=decimal.Decimal(r['v'])
          if t>at:early.append({'period':topic,'received':at,'T':t,'ahead':t-at})
          p=old.get(topic)
          if p and p[0]==t and p[1]>v:drops.append({'period':topic,'T':t,'old':str(p[1]),'new':str(v),'old_received':p[2],'received':at})
          old[topic]=(t,v,at)
except Exception as e:error=repr(e)
finally:
  obj=dict(seconds=round(time.monotonic()-start,3),acks=sorted(acks),counts=dict(counts),drops=drops,early=early,trade_ahead_count=len(trade_ahead),trade_ahead_examples=trade_ahead[:20],trade_age_range=[min(trade_ages),max(trade_ages)] if trade_ages else [],error=error)
  out.write_text(json.dumps(obj,ensure_ascii=False,indent=2));print(json.dumps(obj,ensure_ascii=False))
