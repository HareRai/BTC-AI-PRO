import json
from pathlib import Path
import sys
from test_strategy import sample, NAMES, AT, QUOTE, RULE, PARAM
from app.strategy.config import Profile
from pydantic import ValidationError
out,pack=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=True)
modules=json.loads(pack.read_text())
for n in ["config","engine","validation","risk","lifecycle"]:
    modules[f"app/strategy/{n}.py"]=Path(f"app/strategy/{n}.py").read_text()
cases=[dict(label=f"synthetic-{j}-{side}",name=name,side=side,frame=sample(j,side),
            at=AT,quote=QUOTE,contract=RULE,params=PARAM)
       for j,name in enumerate(NAMES) for side in (1,-1)]
# Canonicalize through JSON once, identical inputs on both runtimes.
cases=json.loads(json.dumps(cases,default=str))
namespace={}
exec(compile((Path(__file__).parent/"probe.py").read_text(),"probe.py","exec"),namespace)
res={"risk":[namespace["run_case"](c) for c in cases],
     "profiles":namespace["check_profiles"](cases[0]["params"])}
for name,obj in (("sources",modules),("cases",cases),("host",res)):
    (out/(name+".json")).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,default=str))
print(len(cases), "synthetic scenarios;",sum(len(c["blocks"]) for c in res["risk"]),"risk/guard rejects;",len(res["profiles"]),"profile boundary cases")


fields = ["capital","risk","cap","min_rr","notional","leverage","fee","slip","funding","max_rank",
          "max_active","minutes","shares","enabled"]
values = [None, True, False, 0, 1, -1, 100, 101, "0","1","-0.01","1e-8","1e-9","1e9","1e10",
          " 1 ","1.123456789","1.000000000","NaN","Infinity",[],{},[1,2,97],[1,2,96],
          "BTC","",{"x":1},1.5,"1.0"]
base = cases[0]["params"]
fuzz = [{"key":key,"value":value,"params":base|{key:value}} for key in fields for value in values]

def validate(p):
    try:
        return {"ok":True,"data":Profile(**p).model_dump(mode="json")}
    except ValidationError:
        return {"ok":False}

(out/"profile-cases.json").write_text(json.dumps(fuzz,ensure_ascii=False))
(out/"profile-host.json").write_text(json.dumps([validate(x["params"]) for x in fuzz],ensure_ascii=False))
print("Independent per-field profile inputs:", len(fuzz))
