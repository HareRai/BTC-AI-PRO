"""Actual public REST history-only equivalent, not Android or live admission."""
import sys,pathlib,contextlib,io,time,json,hashlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery as f
from live_public_probe import page
from app.market import Invalid
from closed_feed import confirmed_period
ns={"json":json,"STEPS":f.market.STEPS,"Invalid":Invalid}
exec(f.extract("tools/android-runtime-lab/assets/closed_feed.py",{"verify_closed_recovery"})[0],ns)
verify=ns["verify_closed_recovery"]
out=pathlib.Path(sys.argv[1]);out.mkdir(exist_ok=False)
now=lambda:time.time_ns()//1000000
mono=lambda:time.monotonic_ns()//1000000
phase=now()%300000
delay=2000-phase if phase<2000 else 302000-phase if 300000-phase<=95000 else 0
if delay:time.sleep(delay/1000)
start,elapsed=now(),mono()
deadline=elapsed+95000
d=dict(open=1798374960000,priorReceipt=1798374979726,start=start)
assert start>=d["priorReceipt"]+300000
starts=[];pairs={};records={};last=None;page_times=[];previous_requested=None;previous_received=None
result=dict(mode="independent public eight-period closed-only",history_confirmed=False,live_ready=False,publish=False)
try:
    for period in reversed(tuple(f.market.STEPS)):
        anchor=f.archive.boundary(period,now())
        pair=[]
        for i in range(2):
            if starts:time.sleep(max(0,3500-(mono()-starts[-1]))/1000)
            # Match the additional native history-only wall receipt pacing;
            # never shorten the original monotonic 3500ms floor.
            while previous_requested is not None:
                wall=now()
                if abs((wall-start)-(mono()-elapsed))>500:raise RuntimeError("clock")
                remaining=max(previous_requested+3500-wall,previous_received+1-wall)
                if remaining<=0:break
                if mono()+remaining+5000>=deadline:raise RuntimeError("deadline")
                time.sleep(min(50,remaining)/1000)
            if mono()+5000>=deadline:raise RuntimeError("deadline")
            if f.archive.boundary(period,now())!=anchor:raise RuntimeError("crossed boundary before request")
            starts.append(mono());last=period;p=page(period,500,anchor)
            page_times.append(dict(period=period,requested=p["requested"],received=p["received"]))
            if not p["requested"]>=start or f.archive.boundary(period,p["received"])!=anchor:raise RuntimeError("crossed boundary after request")
            if previous_requested is not None and (p["requested"]-previous_requested<3500 or p["requested"]<=previous_received):raise RuntimeError("actual wall pacing")
            previous_requested,previous_received=p["requested"],p["received"]
            pair.append(p)
        pairs[period]=pair
    at=now()
    if mono()>deadline or abs((at-start)-(mono()-elapsed))>500:raise RuntimeError("deadline or clock")
    records={period:confirmed_period(period,pairs[period],at) for period in f.market.STEPS}
    result["verification"]=verify(d,pairs,records,at)
    result["history_confirmed"]=result["verification"]["confirmed"] is True
    raw=json.dumps(dict(at=at,recovery=d,periods=pairs),ensure_ascii=False,separators=(',',':')).encode()
    (out/"raw-history.json").write_bytes(raw)
    result["raw_sha256"]=hashlib.sha256(raw).hexdigest();result["rows"]={p:len(records[p]) for p in records}
except Exception as exc:result["failure"]=type(exc).__name__+": "+str(exc)[:120]
finally:
    result.update(read_attempts=len(starts),last_attempt=last,complete_periods=list(pairs),
        min_spacing_ms=min((b-a for a,b in zip(starts,starts[1:])),default=None),min_receipt_spacing_ms=min((b["requested"]-a["requested"] for a,b in zip(page_times,page_times[1:])),default=None),page_times=page_times,duration_ms=mono()-elapsed)
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
