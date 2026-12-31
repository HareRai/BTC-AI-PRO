/** Offline actual bundled Pyodide in Node. Exact historical Android raw
 * capture for initial two original risk states with SYNTHETIC profile.
 * Later synthetic coherent frames for timing original dual prepare/finalize.
 * Not live Android/market/strategy; no ticket or private payload exposed. */
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const assets=path.resolve(process.argv[2]),tools=path.resolve(process.argv[3]),archive=path.resolve(process.argv[4]);
const {loadPyodide}=await import(pathToFileURL(path.join(assets,"pyodide.mjs")).href);
const py=await loadPyodide({indexURL:assets+"/",jsglobals:{}});
await py.loadPackage("pydantic");
const risk=JSON.parse(fs.readFileSync(path.join(assets,"risk-subset.json"),"utf8"));
const observation=JSON.parse(fs.readFileSync(path.join(assets,"source-subset.json"),"utf8"));
const extra=["reference_clock.py","interval_study.py","receipt_replay.py","projection_study.py","market_projection_study.py","native_capture_replay.py"];
const dir="/dual-rolling-research";py.FS.mkdir(dir);
function write(name,source){
 assert.match(name,/^(?:app\/(?:[a-z_]+\/)?[a-z_]+|[a-z_]+)\.py$/);
 const p=dir+"/"+name;if(name.includes("/"))py.FS.mkdirTree(p.slice(0,p.lastIndexOf("/")));py.FS.writeFile(p,source);
}
for(const [name,source] of Object.entries(risk))write(name,source);
for(const name of extra){
 assert.equal(Object.hasOwn(risk,name),false,"normal risk bundle remains time-proof-free");
 write(name,observation[name]);
}
for(const name of ["fixed_envelope_study.py","dual_continuous_study.py","test_fixed_envelope.py","test_dual_continuous_study.py"]){
 write(name,fs.readFileSync(path.join(tools,"nts-rolling-study",name),"utf8"));
}
for(const name of ["check_continuous_observation.py","check_dual_observation.py"])write(name,fs.readFileSync(path.join(tools,"runtime-risk-proof",name),"utf8"));
py.runPython("import sys;sys.path.insert(0,'/dual-rolling-research')");
py.globals.set("_actual_android_archive",fs.readFileSync(archive,"utf8"));
function timed(code){
 const start=performance.now();const result=JSON.parse(py.runPython(code));return {elapsed_ms:Math.round((performance.now()-start)*1000)/1000,result};
}
const actual=timed(`
import json
from native_capture_replay import evidence,native_replay
from projection_study import Point
from dual_continuous_study import DualContinuousStudy,initial_envelope
from check_continuous_observation import SETTINGS
a=json.loads(_actual_android_archive);p,b,proof=a["packet"],a["periods"],a["proof"]
assert native_replay(p,b,proof,full=True)["conditional_both_endpoints_accept"] is True
g,net,refs=evidence(proof["rows"],proof["os"],require_bracket=True)
s=Point(p["startWall"],p["startElapsed"]);prior=[r for r in refs if r.delivered<s.elapsed]
env=initial_envelope(g,p["session"],s,prior,20)
actual=DualContinuousStudy(env)
json.dumps(actual.start(p,b,SETTINGS,refs),ensure_ascii=False)
`);
assert.equal(actual.result.conditional_initial,true);assert.equal(actual.result.ready,false);assert.equal(actual.result.publish,false);
py.globals.delete("_actual_android_archive");
const synthetic=timed(`
from test_dual_continuous_study import make_coherent_synthetic,refs,p,step,SESSION,SETTINGS
sa,sb=make_coherent_synthetic();sr=refs()
ss=DualContinuousStudy(initial_envelope("synthetic",SESSION,p(0),sr[:3],5))
json.dumps(ss.start(sa,sb,SETTINGS,sr))
`);
assert.equal(synthetic.result.conditional_initial,true);
const first=timed("json.dumps(step(ss,sr,74000))");
const prepare=timed("json.dumps(ss.prepare(p(74002),sr))");
const second=timed("json.dumps(step(ss,sr,74100))");
const final=timed("json.dumps(ss.finalize(p(74102),sr))");
assert.equal(first.result.conditional_current,true);assert.equal(prepare.result.conditional_prepared,true);assert.equal(second.result.conditional_current,true);
assert.equal(final.result.conditional_decision_completed,true);assert.equal(final.result.conditional_candidate_agreement,false);
for(const x of [first,prepare,second,final]){assert.equal(x.result.publish,false);assert.equal(x.result.ready,false);}
const timing={scope:"exact archived actual Android initial public data, synthetic profile; synthetic later frames; actual Pyodide Node only",
 actual_initial:actual,synthetic_initial:synthetic,synthetic_first:first,synthetic_prepare:prepare,synthetic_second:second,synthetic_finalize:final,
 initial_15s_node_budget_met:actual.elapsed_ms<15000,step_2s_node_budget_met:first.elapsed_ms<2000&&second.elapsed_ms<2000,
 prepare_finalize_8s_node_budget_met:prepare.elapsed_ms+final.elapsed_ms<8000,actual_android_worker_timing:false,ready:false,publish:false};
console.log(JSON.stringify(timing,null,2));
assert.ok(timing.initial_15s_node_budget_met&&timing.step_2s_node_budget_met&&timing.prepare_finalize_8s_node_budget_met,"Node timing budget refused; never extend original deadline");
