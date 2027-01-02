"""Test the exact original closed verifier and new historical-only fallback.
No network, fabricated history is confined to tests, never published.
"""
import contextlib,io,json,copy
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery as f
from app.market import Invalid
from closed_feed import confirmed_period
# Extract the actual production helper verbatim using the same source loader.
ns={"json":json,"STEPS":f.market.STEPS,"Invalid":Invalid}
exec("\n\n".join(f.extract("tools/android-runtime-lab/assets/closed_feed.py",{"verify_independent_pairs","verify_closed_recovery"})),ns)
verify=ns["verify_closed_recovery"]
target=f.archive.boundary("1m",f.BASE+41000)
prior=f.BASE+41000
start=f.BASE+600000
packet,pairs=f.make(start,1)
cutoff=packet["wall"]
d=dict(open=target,priorReceipt=prior,start=start)
def parsed(p):
    result={}
    for period in f.market.STEPS:
        try:result[period]=confirmed_period(period,p[period],cutoff)
        except (ValueError,KeyError,IndexError,TypeError,ArithmeticError):result[period]=[]
    return result
def run(label,meta,p,want,at=cutoff):
    global count
    try:
        r=verify(meta,p,parsed(p),at)
        v=r["confirmed"] is True and r["live_ready"] is False and r["publish"] is False
    except (ValueError,KeyError,TypeError,ArithmeticError):v=False
    assert v is want,label
    count+=1
count=0
run("all fresh eight periods and affected closed row",d,pairs,True)
run("malformed structure",None,pairs,False)
run("unknown metadata field",dict(d,volume=1),pairs,False)
run("bool target",dict(d,open=True),pairs,False)
run("wrong grid",dict(d,open=target+1),pairs,False)
run("old receipt incompatible",dict(d,priorReceipt=target-1),pairs,False)
run("quiet missing",dict(d,start=prior+299999),pairs,False)
run("future start",dict(d,start=cutoff+1),pairs,False)
run("new acquisition deadline",d,pairs,False,at=start+95001)
m=copy.deepcopy(pairs);del m["5m"];run("missing period",d,m,False)
m=copy.deepcopy(pairs);m["1m"]=m["1m"][:1];run("single 1m",d,m,False)
m=copy.deepcopy(pairs);m["1m"][1]["rows"][-1]["volume"]="99";run("pair conflict",d,m,False)
m=copy.deepcopy(pairs)
for page in m["1m"]:page["rows"]=[r for r in page["rows"] if r["time"]!=target]
run("missing affected",d,m,False)
m=copy.deepcopy(pairs);m["1w"][0]["requested"]=start-1;run("old page",d,m,False)
m=copy.deepcopy(pairs);m["1w"][1]["requested"]=m["1w"][0]["requested"]+3499;run("short pair gap",d,m,False)
m=copy.deepcopy(pairs);m["1d"][0]["requested"]=m["1w"][1]["requested"]+3499;run("cross-period short gap",d,m,False)
m=copy.deepcopy(pairs);m["1d"][0]["requested"]=m["1w"][0]["requested"];run("cross-period reordered",d,m,False)
m=copy.deepcopy(pairs);m["1m"][1]["received"]=cutoff+1;run("future response",d,m,False)
far,no_target=f.make(start+600000*25,1);run("affected outside retained range",dict(d,start=far["startWall"]),no_target,False,at=far["wall"])
print(f"History-only fallback: {count} synthetic checks passed; no live readiness or publication.")
