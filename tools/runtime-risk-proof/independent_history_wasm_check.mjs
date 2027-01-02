import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const assets=path.resolve(process.argv[2]), fixture=JSON.parse(fs.readFileSync(process.argv[3],"utf8"));
const lab=fs.readFileSync(process.argv[4]??path.join(assets,"lab.js"),"utf8");
const closedPy=fs.readFileSync(process.argv[5]??path.join(assets,"closed_feed.py"),"utf8");
const {loadPyodide}=await import(pathToFileURL(path.join(assets,"pyodide.mjs")).href);
const py=await loadPyodide({indexURL:assets+"/",jsglobals:{}});
const packaged=JSON.parse(fs.readFileSync(path.join(assets,"source-subset.json"),"utf8"));
packaged["closed_feed.py"]=closedPy;
const dir="/candidate";py.FS.mkdir(dir);
for(const [name,source] of Object.entries(packaged)){
  const target=dir+"/"+name;
  if(name.includes("/"))py.FS.mkdirTree(target.slice(0,target.lastIndexOf("/")));
  py.FS.writeFile(target,source);
}
py.runPython("import sys;sys.path.insert(0,'/candidate')");
py.runPython(fs.readFileSync(path.join(assets,"lab.py"),"utf8")+"\n"+closedPy);
const panels={"#live-diagnostic":{textContent:""},"#risk-shadow":{textContent:""},"#closed-feed":{textContent:""},"#strategy-observation":{textContent:""}};
let workers=0;
const ctx={window:{},document:{querySelector:s=>panels[s]},Date:class extends Date{static now(){return fixture.at+100}},
  TextDecoder,atob,clearTimeout,setTimeout,console,py,
  Worker:function(){workers++;throw Error("recovery must not use a worker");}};
vm.createContext(ctx);vm.runInContext(lab.split("const status = document.querySelector")[0]+"\npythonRuntime=py;",ctx);
vm.runInContext(fs.readFileSync(path.join(assets,"live-pane.js"),"utf8"),ctx);
const w=ctx.window;
function run(id,f){
  w.beginIndependentHistory(id);
  for(const [k,v] of Object.entries(f.periods))w.pushClosedFeed(id,k,JSON.stringify(v),"");
  w.finishIndependentHistory(id,f.at,JSON.stringify(f.history));
  return panels["#closed-feed"].textContent;
}
assert.match(run(1,fixture),/独立历史核验通过.*未进行实时准入/);
assert.match(panels["#closed-feed"].textContent,/冻结快照，非实时/);
assert.match(panels["#closed-feed"].textContent,/499 根已收盘K线/);
assert.match(panels["#closed-feed"].textContent,/342 根已收盘K线/);
assert.match(panels["#strategy-observation"].textContent,/未评估策略/);
assert.match(panels["#live-diagnostic"].textContent,/未进行实时准入核验/);
let bad=structuredClone(fixture);delete bad.periods["5m"];assert.match(run(2,bad),/独立历史核验未通过/);
bad=structuredClone(fixture);bad.history.start=bad.periods["1w"][0].requested+1;assert.match(run(3,bad),/独立历史核验未通过/);
bad=structuredClone(fixture);bad.periods["1m"][1].rows.at(-1).volume="999";assert.match(run(4,bad),/独立历史核验未通过/);
w.beginIndependentHistory(5);
for(const [k,v] of Object.entries(fixture.periods))w.pushClosedFeed(5,k,JSON.stringify(v),"");
w.finishClosedFeed(5,fixture.at); // never falls back to legacy strategy observation
assert.doesNotMatch(panels["#closed-feed"].textContent,/核验通过/);
w.cancelClosedFeed();w.finishIndependentHistory(5,fixture.at,JSON.stringify(fixture.history));
assert.doesNotMatch(panels["#closed-feed"].textContent,/核验通过/);
w.beginIndependentHistory(6);w.beginIndependentHistory(7);
w.finishIndependentHistory(6,fixture.at,JSON.stringify(fixture.history));
assert.doesNotMatch(panels["#closed-feed"].textContent,/核验通过/);
w.beginIndependentHistory(8);
for(const [k,v] of Object.entries(fixture.periods))w.pushClosedFeed(8,k,JSON.stringify(v),"");
w.finishIndependentHistory(8,fixture.at);
assert.match(panels["#closed-feed"].textContent,/核验未通过/);
assert.equal(workers,0);
console.log("INDEPENDENT_HISTORY_ACTUAL_WASM_PASS: frozen 8 periods, no live/strategy, missing/early/mutated/cancel/restart/mode mismatch blocked.");
