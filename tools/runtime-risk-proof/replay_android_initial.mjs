/** Independent exact public Android initial evidence replay using bundled WASM.
 * No rest requests, retiming, account inputs, strategy publish or synthetic
 * market rows. The instrumentation's explicit synthetic reference profile
 * (already in the test source) is reused only for the original risk check. */
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const assets=path.resolve(process.argv[2]),capture=path.resolve(process.argv[3]),fixture=path.resolve(process.argv[4]),output=path.resolve(process.argv[5]);
const raw=fs.readFileSync(capture,"utf8");
assert.ok(raw.length>0&&raw.length<=16*1024*1024);
const d=JSON.parse(raw);
assert.deepEqual(Object.keys(d).sort(),["packet","periods"]);
assert.equal(d.packet.admissionMode,"closed-dual-v1");
assert.deepEqual(Object.keys(d.packet).sort(),["admissionMode","elapsed","frames","riskInputs","session","startElapsed","startWall","wall"]);
assert.deepEqual(Object.keys(d.periods).sort(),["15m","1d","1h","1m","1w","30m","4h","5m"]);
const {loadPyodide}=await import(pathToFileURL(path.join(assets,"pyodide.mjs")).href);
const py=await loadPyodide({indexURL:assets+"/",jsglobals:{}});
await py.loadPackage("pydantic");
const dir="/android-evidence";py.FS.mkdir(dir);
const risk=JSON.parse(fs.readFileSync(path.join(assets,"risk-subset.json"),"utf8"));
for(const [name,source] of Object.entries(risk)){
  assert.match(name,/^(?:app\/(?:[a-z_]+\/)?[a-z_]+|[a-z_]+)\.py$/);
  const target=dir+"/"+name;
  if(name.includes("/"))py.FS.mkdirTree(target.slice(0,target.lastIndexOf("/")));
  py.FS.writeFile(target,source);
}
py.FS.writeFile(dir+"/check_continuous_observation.py",fs.readFileSync(fixture,"utf8"));
py.runPython("import sys;sys.path.insert(0,'/android-evidence')");
py.globals.set("_android_public",raw);
const result=JSON.parse(py.runPython(`
import json
from continuous_observation import ContinuousObservation
from check_continuous_observation import SETTINGS
_d=json.loads(_android_public)
_r=ContinuousObservation(dual=True)
_v=_r.start(_d["packet"],_d["periods"],SETTINGS)
json.dumps(dict(accepted=_r.observation is not None,ready=_v["ready"],publish=_v["publish"],
    reason=_v["reason"],diagnostic=_v.get("diagnostic"),next_frame=_r.next_frame,
    captured_frames=len(_d["packet"]["frames"])),ensure_ascii=False,allow_nan=False)
`));
assert.equal(result.publish,false);
assert.equal(result.ready,false);
fs.writeFileSync(output, JSON.stringify(result,null,2)+"\n");
console.log("Android exact public initial replay: accepted="+result.accepted+" diagnostic="+(result.diagnostic??"none"));
