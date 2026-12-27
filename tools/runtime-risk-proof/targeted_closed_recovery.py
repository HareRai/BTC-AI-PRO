"""Targeted 1m diagnostic; does NOT meet the complete live admission gate.
Two new REST pages plus a new 1m WS observation, no strategy or public claims
of full readiness. Original candle validation and double-read confirmation.
"""
import contextlib,io,sys,time,threading,json,gzip,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery
from live_public_probe import URL,page
from closed_feed import confirmed_period
from live_observation import Observation
from app.market import STEPS
import live_core as core
from websockets.sync.client import connect

TARGET=1798374960000
TOPIC='BTC-USDT@kline_1m'
OUT=Path(sys.argv[1]);OUT.mkdir(exist_ok=False)
now=lambda:time.time_ns()//1000000
mono=lambda:time.monotonic_ns()//1000000
phase=now()%60000
# A deliberately narrow, safe time before reading within a single minute.
delay=2000-phase if phase<2000 else 62000-phase if phase>30000 else 0
if delay:time.sleep(delay/1000)
assert now()>=1798374979726+95000+300000
o=Observation();ready=threading.Event();stop=threading.Event();lock=threading.RLock()
frames=[];pairs=[];errors=[];starts=[];start=mono();deadline=start+30000
opened_wall=None;opened_elapsed=None;sid=None
result=dict(mode='targeted independent 1m closed-only diagnostic',target_open=TARGET,
    full_ready=False,publish=False,targeted_closed_recovery=False)
def listener():
    global opened_wall,opened_elapsed,sid
    try:
        with connect(URL,open_timeout=10,close_timeout=2,max_size=1048576) as ws:
            with lock:
                sid=o.opened(ws.send);opened_wall=now();opened_elapsed=mono()
            ws.send(json.dumps(dict(id=TOPIC,dataType=TOPIC,reqType='sub')))
            total=0
            while mono()<deadline and not stop.is_set():
                try:raw=ws.recv(timeout=1)
                except TimeoutError:continue
                at,elapsed=now(),mono()
                if isinstance(raw,bytes):raw=(gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577) if raw.startswith(b'\x1f\x8b') else raw).decode('utf-8','strict')
                total+=len(raw.encode('utf-8'))
                with lock:
                    if stop.is_set():break
                    if total>8*1024*1024 or len(frames)>=4096:raise ValueError('frame bound')
                    frames.append(dict(wall=at,elapsed=elapsed,raw=raw))
                    if elapsed-opened_elapsed>=20000 or abs((at-opened_wall)-(elapsed-opened_elapsed))>500:raise ValueError('time bound')
                    if not o.feed(sid,raw):raise ValueError(o.last_failure or 'invalid frame')
                    if TOPIC in o.acks and o.last_ping and o.forming.get('1m'):ready.set()
    except Exception as exc:errors.append(type(exc).__name__+': '+str(exc)[:120])
    finally:stop.set()
t=threading.Thread(target=listener,daemon=True);t.start()
try:
    if not ready.wait(14) or stop.is_set():raise RuntimeError('no ack, forming or heartbeat')
    anchor=core.boundary('1m',now())
    for i in range(2):
        if starts:time.sleep(max(0,3500-(mono()-starts[-1]))/1000)
        if stop.is_set() or mono()+5000>=min(deadline,opened_elapsed+20000):raise RuntimeError('session/deadline')
        st=mono();starts.append(st)
        p=page('1m',500,anchor)
        if stop.is_set():raise RuntimeError('closed during read')
        pairs.append(p)
    with lock:
        end,elapsed=now(),mono()
        if stop.is_set() or elapsed>=min(deadline,opened_elapsed+20000) or abs((end-opened_wall)-(elapsed-opened_elapsed))>500:raise ValueError('capture time')
        stop.set()
    # Independently replay the exact captured raw frames at their actual
    # receipt times. One subscription never counts as full readiness.
    old_now,old_time=core.now,core.time
    from types import SimpleNamespace
    clock=[opened_wall]
    try:
        core.now=lambda:clock[0];core.time=SimpleNamespace(time=lambda:clock[0]/1000)
        r=Observation();s=r.opened(lambda _:None)
        prev_wall,prev_elapsed=opened_wall,opened_elapsed
        for f in frames:
            if not prev_wall<=f['wall']<=end or not prev_elapsed<=f['elapsed']<=elapsed or abs((f['wall']-opened_wall)-(f['elapsed']-opened_elapsed))>500:raise ValueError('raw ordering')
            clock[0]=f['wall']
            if not r.feed(s,f['raw']):raise ValueError(r.last_failure or 'invalid replay frame')
            prev_wall,prev_elapsed=f['wall'],f['elapsed']
        clock[0]=end
        # Actual double read; never combine partial pairs or use forming bar.
        rows=confirmed_period('1m',pairs,end)
        matched=[json.loads(record[1]) for record in rows if json.loads(record[1])['time']==TARGET]
        forming=r.forming.get('1m',{})
        if not (r.acks=={TOPIC} and r.last_ping and 0<=end-r.last_ping<=25000 and len(matched)==1
            and matched[0]['closed'] is True and matched[0]['end']==TARGET+STEPS['1m']
            and all(p['requested']>=opened_wall and TARGET+60000<=p['requested'] for p in pairs)
            and forming.get('time')==anchor==core.boundary('1m',end) and anchor>TARGET
            and forming.get('closed') is False and forming.get('source')=='BingX WS'
            and opened_wall<=forming.get('updated',0)<=end and end-forming['updated']<=30000):
            raise ValueError('affected bar/successor/heartbeat missing')
        payload=json.dumps(dict(frames=frames,pairs=pairs,opened_wall=opened_wall,opened_elapsed=opened_elapsed,end=end,elapsed=elapsed),ensure_ascii=False,separators=(',',':')).encode()
        (OUT/'raw-targeted.json').write_bytes(payload)
        result.update(targeted_closed_recovery=True,raw_sha256=hashlib.sha256(payload).hexdigest(),
            confirmed_rows=len(rows),affected_end=matched[0]['end'],successor_open=forming['time'],
            successor_received=forming['updated'],cutoff=end)
    finally:core.now,core.time=old_now,old_time
except Exception as exc:result['failure']=type(exc).__name__+': '+str(exc)[:120]
finally:
    stop.set();t.join(15)
    result.update(read_attempts=len(starts),pair_complete=len(pairs)==2,
        min_gap_ms=starts[1]-starts[0] if len(starts)==2 else None,frames=len(frames),
        duration_ms=mono()-start,errors=errors)
    (OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
