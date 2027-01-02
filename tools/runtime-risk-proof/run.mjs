import {loadPyodide} from "pyodide";
import { readFileSync,writeFileSync } from "node:fs";
import { join } from "node:path";
import assert from "node:assert/strict";
const out=process.argv[2];
assert.ok(out,"argument: prepared output directory");
const read=f=>readFileSync(join(out,f),"utf8");
const rt=await loadPyodide();
await rt.loadPackage("pydantic");
console.log("Experimental WASM validation dependency:",rt.runPython("import pydantic; pydantic.__version__"));
for(const [path,data] of Object.entries(JSON.parse(read("sources.json")))){
  rt.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
  rt.FS.writeFile(path,data);
}
rt.FS.writeFile("cases.json",read("cases.json"));
rt.FS.writeFile("profile-cases.json",read("profile-cases.json"));
rt.runPython(readFileSync(new URL("./probe.py", import.meta.url), "utf8"));
const result=JSON.parse(rt.runPython(`import json
cases = json.load(open("cases.json"))
json.dumps({"risk":[run_case(c) for c in cases],"profiles":check_profiles(cases[0]["params"])},ensure_ascii=False,allow_nan=False,default=str)`));
assert.deepEqual(result,JSON.parse(read("host.json")));
const profile=JSON.parse(rt.runPython(`def fuzz(p):
    try: return {"ok":True,"data":Profile(**p).model_dump(mode="json")}
    except ValidationError: return {"ok":False}
json.dumps([fuzz(x["params"]) for x in json.load(open("profile-cases.json"))],ensure_ascii=False)`));
assert.deepEqual(profile,JSON.parse(read("profile-host.json")));
writeFileSync(join(out,"wasm-result.json"),JSON.stringify(result,null,2));
console.log("Exact synthetic parity:",result.risk.length,"plans,",
  result.risk.reduce((n,row)=>n+Object.keys(row.blocks).length,0),"rejections;",
  result.profiles.length+profile.length,"profile cases. No live publication.");
