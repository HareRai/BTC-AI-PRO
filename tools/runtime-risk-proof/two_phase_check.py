"""Synthetic two-stage protocol and independent positive candidate math checks."""
import copy
import json
from live_replay_check import fixture
from input_check import SETTINGS
from two_phase_eval import TwoPhase, decision_on_fresh_observation

def later(p,delta=100):
    q=copy.deepcopy(p)
    q["wall"]+=delta;q["elapsed"]+=delta
    # Append a real-shaped synthetic trade receipt with a newer price/time.
    q["frames"].append(dict(wall=q["wall"],elapsed=q["elapsed"],raw=json.dumps(dict(code=0,dataType="BTC-USDT@trade",
        data=[dict(s="BTC-USDT",p="101",q="1",t="2",T=q["wall"])]))))
    return q

def check():
    results={}
    p,r=fixture()
    for pair in r.values():
        for j,row in enumerate(pair[0]["rows"]):
            close=100+j/10+(j%17)/5
            row.update(open=str(close),high=str(close+1),low=str(close-1),close=str(close),volume=100+j%17)
        pair[1]["rows"]=copy.deepcopy(pair[0]["rows"])
    tx=TwoPhase()
    assert tx.prepare(p,r,SETTINGS)["state"]=="等待第二次实时核验"
    out=tx.finalize(later(p),r)
    assert not out["publish"] and "ticket" not in out,out
    assert out["state"] in ("无合格候选或风控拒绝","行情或结构变化"),out
    results["valid new receipt"]=out["state"]
    assert tx.finalize(later(p),r)["state"]=="未取得首次核验"
    results["one use"]="blocked"
    for label,mutate in [
        ("changed connection",lambda q,rows:q.update(session=2)),
        ("frames replaced",lambda q,rows:q["frames"][0].update(raw="Ping")),
        ("risk revision",lambda q,rows:q["riskInputs"]["premiumIndex"]["raw"]["data"].update(markPrice="101")),
        ("changed candles",lambda q,rows:rows["1m"][0]["rows"][-1].update(volume="12")),
        ("missing historical frames",lambda q,rows:q["frames"].pop(5)),
        ("clock backwards",lambda q,rows:q.update(elapsed=p["elapsed"])),
    ]:
        tx=TwoPhase();assert tx.prepare(p,r,SETTINGS)["state"]=="等待第二次实时核验"
        q,rows=later(p),copy.deepcopy(r);mutate(q,rows)
        res=tx.finalize(q,rows)
        assert not res["publish"] and "ticket" not in res and res["state"]=="会话、历史或风险证据变化",(label,res)
        results[label]="blocked"
    stale=later(p,15001);stale["frames"].pop()
    for label,q in [("freshness expired",stale),("close boundary crossed",later(p,60000))]:
        tx=TwoPhase();assert tx.prepare(p,r,SETTINGS)["state"]=="等待第二次实时核验"
        res=tx.finalize(q,r)
        assert not res["publish"] and "ticket" not in res,(label,res)
        assert res["state"] in ("第二次行情准入未通过","二次风险复核无效"),res
        results[label]="blocked"
    tx=TwoPhase();assert tx.prepare(p,r,SETTINGS|{"capital":"NaN"})["state"]=="参考方案或计算条件无效"
    assert tx.finalize(later(p),r)["state"]=="未取得首次核验"
    results["invalid profile"]="blocked"
    print(json.dumps(results,ensure_ascii=False))
    return results

if __name__=="__main__":
    check()
