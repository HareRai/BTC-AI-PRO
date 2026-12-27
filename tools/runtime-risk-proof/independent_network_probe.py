"""Independent network-only diagnostic. No recovery, live admission or publication."""
import sys,pathlib,contextlib,io,time,json,hashlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery as f
BASE="https://open-api.bingx.com/openApi/swap/v3/quote/klines"
from urllib.parse import urlencode
import subprocess,tempfile

# Diagnostic transport only. Never relax the independent verifier or use
# these observations as a live quote. One HTTP transfer per scheduled read.
transfer_times=[]
def page(period, limit, end):
    query=urlencode(dict(symbol="BTC-USDT",interval=period,limit=limit,endTime=end-1))
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)
        requested=now();started=mono()
        cmd=["curl","--disable","--silent","--show-error","--retry","0","--proto","=https",
            "--connect-timeout","8","--max-time","10","--max-filesize","262144",
            "--header","Accept: application/json","--output",str(path/"body"),
            "--dump-header",str(path/"headers"),"--write-out","%{json}",BASE+"?"+query]
        try:
            response=subprocess.run(cmd,capture_output=True,timeout=11,check=False)
        except subprocess.TimeoutExpired:
            transfer_times.append(dict(period=period,requested=requested,elapsed_ms=mono()-started,error="process deadline"))
            raise RuntimeError("transport process deadline")
        received=now();spent=mono()-started
        meta=json.loads(response.stdout)
        phase={k:meta.get(k) for k in ("http_code","time_namelookup","time_connect","time_appconnect","time_pretransfer","time_starttransfer","time_total","size_download","num_redirects")}
        transfer_times.append(dict(period=period,requested=requested,received=received,elapsed_ms=spent,exit_code=response.returncode,**phase))
        if response.returncode:raise RuntimeError("transport exit "+str(response.returncode))
        if meta.get("http_code")!=200 or meta.get("num_redirects")!=0:raise ValueError("REST redirect/status "+str(meta.get("http_code")))
        headers=(path/"headers").read_text(errors="replace").splitlines()
        for header in headers:
            if header.lower().startswith("x-ratelimit-requests-remain:"):
                val=header.split(":",1)[1].strip()
                if val.isdigit() and int(val)==0:raise ValueError("public quota zero")
        raw=(path/"body").read_bytes()
        if len(raw)>262144 or received-requested>10000 or spent>10000:raise ValueError("response bound")
    obj=json.loads(raw)
    if type(obj.get("code")) is not int or obj["code"]!=0:raise ValueError("REST business code "+str(obj.get("code"))[:20])
    return dict(requested=requested,received=received,end=end,rows=obj["data"])

from closed_feed import confirmed_period

def minute_wait_ms(wall):
    phase=wall%60000
    if phase<2000:return 2000-phase
    # Reserve two bounded transfers and avoid selecting the minute during
    # the inter-request pacing delay. Both actual reads still share one end.
    if 60000-phase<=24000:return 62000-phase
    return 0

if sys.argv[1:]==["--self-test"]:
    packet,pairs=f.make(f.BASE,1)
    assert all(confirmed_period(p,pairs[p],packet["wall"]) for p in f.market.STEPS)
    for phase,expected in [(0,2000),(1999,1),(2000,0),(35999,0),(36000,26000),(59999,2001)]:
        assert minute_wait_ms(phase)==expected
    print("Original eight-period synthetic closed-pair and six minute-window checks passed; no network.")
    sys.exit(0)
out=pathlib.Path(sys.argv[1]);out.mkdir(exist_ok=False)
now=lambda:time.time_ns()//1000000
mono=lambda:time.monotonic_ns()//1000000
phase=now()%300000
delay=2000-phase if phase<2000 else 302000-phase if 300000-phase<=95000 else 0
if delay:time.sleep(delay/1000)
start,elapsed=now(),mono()
deadline=elapsed+95000
starts=[];pairs={};records={};last=None;page_times=[];previous_requested=None;previous_received=None
result=dict(mode="independent public eight-period closed-only network diagnostic",history_confirmed=False,live_ready=False,publish=False,connect_timeout_ms=8000,accepted_response_limit_ms=10000,transport="curl diagnostic (not Android)")
try:
    for period in reversed(tuple(f.market.STEPS)):
        anchor=None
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
                if mono()+remaining+11000>=deadline:raise RuntimeError("deadline")
                time.sleep(min(50,remaining)/1000)
            if i==0 and period=="1m":
                while True:
                    wait=minute_wait_ms(now())
                    if not wait:break
                    if mono()+wait+22000>=deadline:raise RuntimeError("minute safe window exceeds deadline")
                    time.sleep(wait/1000)
            if mono()+11000>=deadline:raise RuntimeError("deadline")
            if abs((now()-start)-(mono()-elapsed))>500:raise RuntimeError("clock")
            # First anchor only after all pacing and safe-window delay.
            if i==0:anchor=f.archive.boundary(period,now())
            if f.archive.boundary(period,now())!=anchor:raise RuntimeError("crossed boundary before request")
            starts.append(mono());last=period;p=page(period,500,anchor)
            page_times.append(dict(period=period,requested=p["requested"],received=p["received"]))
            if not p["requested"]>=start or f.archive.boundary(period,p["received"])!=anchor:raise RuntimeError("crossed boundary after request")
            if previous_requested is not None and (p["requested"]-previous_requested<3500 or p["requested"]<=previous_received):raise RuntimeError("actual wall pacing")
            previous_requested,previous_received=p["requested"],p["received"]
            pair.append(p)
        confirmed_period(period,pair,now())
        pairs[period]=pair
    at=now()
    if mono()>deadline or abs((at-start)-(mono()-elapsed))>500:raise RuntimeError("deadline or clock")
    records={period:confirmed_period(period,pairs[period],at) for period in f.market.STEPS}
    if not all(records[p] for p in f.market.STEPS):raise RuntimeError("incomplete closed periods")
    result["history_confirmed"]=True
    raw=json.dumps(dict(at=at,periods=pairs),ensure_ascii=False,separators=(",",":")).encode()
    # Only public market summary and hashes are logged; no account or other data.
    result["raw_sha256"]=hashlib.sha256(raw).hexdigest();result["rows"]={p:len(records[p]) for p in records}
except Exception as exc:result["failure"]=type(exc).__name__+": "+str(exc)[:120]
finally:
    result.update(read_attempts=len(starts),last_attempt=last,complete_periods=list(pairs),
        min_spacing_ms=min((b-a for a,b in zip(starts,starts[1:])),default=None),min_receipt_spacing_ms=min((b["requested"]-a["requested"] for a,b in zip(page_times,page_times[1:])),default=None),page_times=page_times,transfer_times=transfer_times,duration_ms=mono()-elapsed)
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=True))
# A diagnostic may finish with a negative result; no runtime CI pass asserted.
sys.exit(0 if result["history_confirmed"] else 1)
