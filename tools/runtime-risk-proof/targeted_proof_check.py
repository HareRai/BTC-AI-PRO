"""Independent replay of captured public 1m source frames, negative mutations.
Mutations are test data only and never reported as actual market evidence.
"""
import sys,pathlib,io,contextlib,copy,json,hashlib,gzip
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery
from recovery_proof import verify_targeted_recovery
path=pathlib.Path(sys.argv[1]);data=path.read_bytes()
if data.startswith(b"\x1f\x8b"):data=gzip.decompress(data)
raw=json.loads(data)
prior=dict(affected_open=1798374960000,prior_receipt=1798374979726,prior_closed_upper_bound=1798374979726+95000)
count=0
def run(label,obj,want,**over):
    global count
    cfg=dict(prior,**over);r=verify_targeted_recovery(obj,**cfg)
    assert r["targeted_closed_recovery"] is want and r["full_ready"] is False and r["publish"] is False,(label,r)
    count+=1;return r
good=run("actual unaltered independent recording",raw,True)
assert good["confirmed_rows"]==499
run("invalid target",raw,False,affected_open=True)
run("wrong grid",raw,False,affected_open=prior["affected_open"]+1)
run("wrong prior receipt",raw,False,prior_receipt=prior["affected_open"]-1)
run("wrong prior close",raw,False,prior_closed_upper_bound=prior["prior_receipt"]+95001)
m=copy.deepcopy(raw);m["opened_wall"]=prior["prior_closed_upper_bound"]+299999
run("premature",m,False)
m=copy.deepcopy(raw);m["opened_elapsed"]=True
run("bad monotonic type",m,False)
m=copy.deepcopy(raw);m["elapsed"]+=501
run("monotonic mismatch",m,False)
m=copy.deepcopy(raw);m["frames"]=m["frames"][1:]
run("absent first ack",m,False)
m=copy.deepcopy(raw);m["frames"]=[x for x in m["frames"] if x["raw"]!="Ping"]
run("absent heartbeat",m,False)
m=copy.deepcopy(raw);m["frames"][1]["wall"]=m["end"]+1
run("future frame",m,False)
m=copy.deepcopy(raw);m["frames"][1]["raw"]='{"code":0,"id":"BTC-USDT@trade"}'
run("unexpected topic",m,False)
m=copy.deepcopy(raw);m["frames"]=[]
run("no frames",m,False)
m=copy.deepcopy(raw);m["pairs"]=m["pairs"][:1]
run("only one REST page",m,False)
m=copy.deepcopy(raw);m["pairs"][1]["requested"]=m["pairs"][0]["requested"]+3499
run("pacing below 3500ms",m,False)
m=copy.deepcopy(raw);m["pairs"][0]["requested"]=m["opened_wall"]-1
run("old REST page",m,False)
m=copy.deepcopy(raw);next(r for r in m["pairs"][1]["rows"] if r["time"]==prior["affected_open"])["volume"]="999999"
run("conflicting closed row",m,False)
m=copy.deepcopy(raw)
for page in m["pairs"]:page["rows"]=[r for r in page["rows"] if r["time"]!=prior["affected_open"]]
run("affected bar absent",m,False)
m=copy.deepcopy(raw)
for page in m["pairs"]:
    page["rows"]=[r for r in page["rows"] if r["time"]!=page["end"]]
    page["rows"][-1]["time"]+=60000
run("gap or only forming target",m,False)
m=copy.deepcopy(raw);m["frames"]=[f for f in m["frames"] if f["raw"]=="Ping" or '"data"' not in f["raw"]]
run("no current forming observation",m,False)
m=copy.deepcopy(raw)
last=None
for f in m["frames"]:
    if f["raw"]=="Ping":continue
    obj=json.loads(f["raw"])
    if obj.get("data") and obj.get("dataType")=="BTC-USDT@kline_1m":
        if last is None:last=obj["data"][0]
        else:
            obj["data"][0]["v"]="0";f["raw"]=json.dumps(obj);break
run("new forming volume regression",m,False)
print(json.dumps(dict(actual_sha256=hashlib.sha256(data).hexdigest(),actual_result=good,tests=count,negative=count-1),ensure_ascii=False))
