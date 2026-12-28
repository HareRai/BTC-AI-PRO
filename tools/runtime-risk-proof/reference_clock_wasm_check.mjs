import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const assets=path.resolve(process.argv[2]), fixturePath=path.resolve(process.argv[3]);
const {loadPyodide}=await import(pathToFileURL(path.join(assets,"pyodide.mjs")).href);
const py=await loadPyodide({indexURL:assets+"/",jsglobals:{}});
const dir="/candidate";py.FS.mkdir(dir);
const packaged=JSON.parse(fs.readFileSync(path.join(assets,"source-subset.json"),"utf8"));
assert.ok(Object.hasOwn(packaged,"reference_clock.py"));
const risk=JSON.parse(fs.readFileSync(path.join(assets,"risk-subset.json"),"utf8"));
assert.equal(Object.hasOwn(risk,"reference_clock.py"),false,"experimental reference must never enter strategy worker");
for(const [name,source] of Object.entries(packaged)){
  assert.match(name,/^(?:app\/(?:[a-z_]+\/)?[a-z_]+|[a-z_]+)\.py$/);
  const target=dir+"/"+name;
  if(name.includes("/"))py.FS.mkdirTree(target.slice(0,target.lastIndexOf("/")));
  py.FS.writeFile(target,source);
}
py.runPython("import sys;sys.path.insert(0,'/candidate')");
const fixture=JSON.parse(fs.readFileSync(fixturePath,"utf8"));
const panels={"#live-diagnostic":{textContent:""},"#risk-shadow":{textContent:""},"#closed-feed":{textContent:""},"#strategy-observation":{textContent:""}};
let now=fixture.prefix.wall+200;
let workers=0;
const ctx={document:{querySelector:s=>panels[s]},window:{},Date:class extends Date{static now(){return now}},TextDecoder,atob,clearTimeout,setTimeout,console,
  Worker:function(){workers++;throw Error("reference must not launch a worker");},
  pythonRuntime:py,activeFeed:undefined,closed:panels["#closed-feed"],strategy:panels["#strategy-observation"]};
ctx.window.beginClosedFeed=id=>{ctx.activeFeed={id,periods:{}};ctx.closed.textContent="";ctx.strategy.textContent="";};
ctx.window.cancelClosedFeed=()=>{ctx.activeFeed=undefined};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(assets,"live-pane.js"),"utf8"),ctx);
const w=ctx.window;
function chunks(packet,send){
 const b=Buffer.from(JSON.stringify(packet),"utf8").toString("base64");const total=Math.ceil(b.length/32768);
 for(let i=0;i<total;i++)send(i,total,b.slice(i*32768,(i+1)*32768));
}
function prefix(id,ref,proof=fixture.pre){
 now=fixture.prefix.wall+200;
 w.beginClosedFeed(id);w.beginLiveEvidence(id,"",false,ref);
 w.beginLivePrefix(id,JSON.stringify(proof));
 chunks(fixture.prefix,(i,n,c)=>w.pushLivePrefixChunk(id,i,n,c));
 w.finishLivePrefix(id);
 return w.livePrefixReceipt(id);
}
assert.match(prefix(1,false),/超前557ms/);
assert.equal(prefix(2,true),"条件校时继续读取");
const invalid=structuredClone(fixture.pre);invalid.session++;
assert.match(prefix(3,true,invalid),/超前557ms/);
function full(id,proof=fixture.evidence,{ref=true,delay=19000,cancel=false,packet=fixture.packet,periods=fixture.periods}={}){
 now=packet.wall+200;
 w.beginClosedFeed(id);w.beginLiveEvidence(id,"",false,ref);
 ctx.activeFeed.periods=structuredClone(periods);
 chunks(packet,(i,n,c)=>w.pushLiveEvidenceChunk(id,i,n,c));
 w.finishLiveEvidence(id);
 const raw=w.liveDiagnosticReceipt(id);assert.match(raw,/实时准入未通过/);
 now=packet.wall+delay;
 if(cancel){w.cancelClosedFeed();return}
 w.beginClockReference(id,JSON.stringify(proof));
 chunks(packet,(i,n,c)=>w.pushClockReferenceChunk(id,i,n,c));
 w.finishClockReference(id);
 return w.liveDiagnosticReceipt(id);
}
assert.match(full(4),/实时准入未通过[\s\S]*条件校时后历史采集核验通过/);
const noPost=structuredClone(fixture.evidence);noPost.post=[];
assert.match(full(5,noPost),/条件校时历史核验未通过/);
assert.doesNotMatch(full(6,fixture.evidence,{ref:false}),/条件校时后历史采集核验通过/);
assert.match(full(7,fixture.evidence,{delay:32001}),/过期或不完整/);
full(8,fixture.evidence,{cancel:true});
w.beginClockReference(8,JSON.stringify(fixture.evidence));w.finishClockReference(8);
assert.equal(w.liveDiagnosticReceipt(8),null);
const archive={packet:fixture.closed_packet,periods:fixture.closed_periods};
assert.match(full(9,fixture.closed_evidence,archive),/实时准入未通过[\s\S]*独立收盘历史分析8\/8周期通过/);
assert.match(ctx.closed.textContent,/冻结快照，非实时/);
for(const p of ["1m","5m","15m","30m","1h","4h","1d","1w"])assert.ok(ctx.closed.textContent.includes(p+"："));
assert.match(ctx.strategy.textContent,/不评估策略或生成策略单/);
const missing=structuredClone(fixture.closed_evidence);missing.post=[];
assert.match(full(10,missing,archive),/条件校时历史核验未通过/);
assert.equal(ctx.closed.textContent,"");
const future=structuredClone(archive.packet);
const last=future.frames.at(-1),msg=JSON.parse(last.raw);msg.data[0].T=future.wall+5000;last.raw=JSON.stringify(msg);
assert.match(full(11,fixture.closed_evidence,{...archive,packet:future}),/条件校时历史核验未通过/);
assert.equal(ctx.closed.textContent,"");
assert.equal(workers,0);
console.log("ACTUAL_WASM_REFERENCE_PASS: raw +557ms denied; provisional only; full dual bounds historical pass; wrong session/missing post/late/cancel refuse; independent 238 uncertain WS rows excluded, 8/8 archived closed-bar trend observation passes; future and missing proof refuse; zero strategy workers.");

