"""One independent real public host acquisition after the known 1m anomaly.
No change to APK/strategy/REST validators; no retry on error or rate limit.
The old session contributes only an opening-time coordinate, never values.
"""
import contextlib,io,sys,time,threading,json,gzip,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery as extracted
from live_public_probe import URL,page
from live_recording_probe import meta
from live_observation import Observation
from recovery_proof import recover_affected
from app.market import STEPS
import live_core as core
from websockets.sync.client import connect
TARGET=1798374960000
OUT=Path(sys.argv[1])
OUT.mkdir(exist_ok=False)
now=lambda:time.time_ns()//1000000
mono=lambda:time.monotonic_ns()//1000000
# Native 5m safe window, five-minute quiet following observed failed frame.
phase=now()%300000
delay=2000-phase if phase<2000 else 300000-phase+2000 if 300000-phase<=95000 else 0
if delay:time.sleep(delay/1000)
assert now()>=1798374979726+95000+300000
start_mono=mono()
deadline=start_mono+95000
lock=threading.RLock();ready=threading.Event();stop=threading.Event()
o=Observation();packet=None;error=[];reads=[];periods={};inputs={}
def ws_worker():
    global packet
    try:
        with connect(URL,open_timeout=10,close_timeout=2,max_size=1048576) as ws:
            with lock:
                sid=o.opened(ws.send)
                packet=dict(session=sid,startWall=now(),startElapsed=mono(),frames=[])
            for t in core.TOPICS:ws.send(json.dumps(dict(id=t,dataType=t,reqType='sub')))
            size=0
            while not stop.is_set() and mono()<deadline:
                try:raw=ws.recv(timeout=1)
                except TimeoutError:continue
                wall,elapsed=now(),mono()
                if isinstance(raw,bytes):
                    raw=gzip.GzipFile(fileobj=io.BytesIO(raw)).read(1048577).decode('utf-8','strict') if raw.startswith(b'\x1f\x8b') else raw.decode('utf-8','strict')
                size+=len(raw.encode('utf-8'))
                with lock:
                    if stop.is_set():break
                    if size>8*1024*1024 or len(packet['frames'])>=4096:raise ValueError('frame limits')
                    packet['frames'].append(dict(wall=wall,elapsed=elapsed,raw=raw))
                    if not o.feed(sid,raw):
                        error.append(f'WS strict original rejection: {o.last_failure}')
                        break
                    if o.state=='connected' and o.last_ping:ready.set()
    except Exception as exc:error.append(type(exc).__name__+': '+str(exc)[:100])
    finally:stop.set()
thread=threading.Thread(target=ws_worker,daemon=True);thread.start()
last=-100000
def read(label,call):
    global last
    if last>=0:time.sleep(max(0,3500-(mono()-last))/1000)
    if stop.is_set() or mono()+5000>=deadline:raise RuntimeError('closed or deadline')
    last=mono();reads.append(dict(label=label,elapsed=last))
    value=call()
    if stop.is_set() or mono()>=deadline:raise RuntimeError('closed during read')
    return value
result=dict(mode='strict independent host-only acquisition',target_open=TARGET,publish=False,ready=False)
try:
    if not ready.wait(25) or stop.is_set():raise RuntimeError('ack and heartbeat unavailable')
    for period in reversed(tuple(STEPS)):
        if period=='1m':
            for name in ('contracts','premiumIndex','fundingRate'):inputs[name]=read(name,lambda name=name:meta(name))
        anchor=core.boundary(period,now())
        pages=[]
        for i in range(2):
            pages.append(read(period,lambda period=period,anchor=anchor:page(period,500,anchor)))
            if core.boundary(period,pages[-1]['requested'])!=anchor or core.boundary(period,pages[-1]['received'])!=anchor:raise RuntimeError('crossed boundary')
        periods[period]=pages
    with lock:
        if stop.is_set():raise RuntimeError('socket closed before freeze')
        packet.update(wall=now(),elapsed=mono(),riskInputs=inputs)
        stop.set()
    evidence=json.dumps(dict(packet=packet,periods=periods),ensure_ascii=False,separators=(',',':')).encode()
    (OUT/'raw-fresh.json').write_bytes(evidence)
    result['raw_sha256']=hashlib.sha256(evidence).hexdigest()
    result['replay']=recover_affected(packet,periods,affected_open=TARGET,prior_receipt=1798374979726,prior_closed_upper_bound=1798374979726+95000)
    result['ready']=result['replay']['ready'] and result['replay'].get('inspection',{}).get('both_independent_rest') is True
except Exception as exc:result['failure']=type(exc).__name__+': '+str(exc)[:100]
finally:
    stop.set();thread.join(15)
    result.update(read_attempts=len(reads),min_gap_ms=min((b['elapsed']-a['elapsed'] for a,b in zip(reads,reads[1:])),default=None),session_duration_ms=mono()-start_mono,frames=len(packet['frames']) if packet else 0,errors=error,complete_periods=list(periods),last_attempt=reads[-1]['label'] if reads else None)
    (OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
