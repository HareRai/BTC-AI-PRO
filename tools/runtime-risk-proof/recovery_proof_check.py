"""Synthetic-only tests of independently confirmed affected-bar recovery."""
import sys,pathlib,contextlib,io,copy,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import check_fresh_recovery as f
from recovery_proof import recover_affected
BASE=f.BASE
old_recv=BASE+41000
target=f.archive.boundary("1m",old_recv)
fresh_start=BASE+600000
b,rows=f.make(fresh_start,1)
count=0
def run(label,packet,pairs,want,**override):
    global count
    params=dict(affected_open=target,prior_receipt=old_recv,prior_closed_upper_bound=BASE+73000)
    params.update(override)
    out=recover_affected(packet,pairs,**params)
    assert out["ready"] is want and out["publish"] is False,(label,out)
    if want:assert out["inspection"]["affected_open"]==target and out["inspection"]["both_independent_rest"] is True
    count+=1
run("new independent complete pair and successor",b,rows,True)
run("boolean malformed target",b,rows,False,affected_open=True)
run("misaligned target",b,rows,False,affected_open=target+1)
run("prior receipt outside affected candle",b,rows,False,prior_receipt=target+60000)
run("prior end before fail",b,rows,False,prior_closed_upper_bound=old_recv-1)
run("impossible previously closed upper bound",b,rows,False,prior_closed_upper_bound=old_recv+95001)
bad=copy.deepcopy(b);bad["startWall"]=BASE+372999
run("too early after previous close",bad,rows,False)
old,pold=f.make(BASE,1,bad_at=41000,bad_period="1m")
run("old abnormal packet",old,pold,False)
run("same generation number old pairs",b,pold,False)
bad=copy.deepcopy(b);bad["frames"]=old["frames"]+bad["frames"]
run("old frame mixing",bad,rows,False)
bad=copy.deepcopy(rows);bad["1m"][0]=copy.deepcopy(pold["1m"][0])
run("old half pair",b,bad,False)
bad=copy.deepcopy(rows);bad["1m"][1]["rows"][-1]["volume"]="999"
run("contradictory closed evidence",b,bad,False)
bad=copy.deepcopy(rows)
for page in bad["1m"]:page["rows"]=[r for r in page["rows"] if r["time"]!=target]
run("affected candle missing",b,bad,False)
far,farrows=f.make(BASE+600000*30,1)
run("affected bar aged outside 200 row history",far,farrows,False)
bad=copy.deepcopy(b);bad["frames"]=[fr for fr in bad["frames"] if 'kline_1m' not in fr["raw"] or '"id"' in fr["raw"]]
run("new valid forming candle absent",bad,rows,False)
bad=copy.deepcopy(b);bad["frames"]=[fr for fr in bad["frames"] if 'kline_1m' not in fr["raw"] or '"id"' in fr["raw"] or fr["wall"]<fresh_start+60000]
run("new current minute stale at capture",bad,rows,False)
bad,rr=f.make(fresh_start,1,bad_at=41000,bad_period="1m")
run("new regression fails again",bad,rr,False)
bad=copy.deepcopy(b);bad["frames"]=[fr for fr in bad["frames"] if 'BTC-USDT@trade' not in fr["raw"] or '"id"' in fr["raw"]]
run("new quote absent",bad,rows,False)
print(f"Independent affected-bar recovery: {count} synthetic tests passed; no publication.")
