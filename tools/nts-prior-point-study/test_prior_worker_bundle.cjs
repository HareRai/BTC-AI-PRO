"use strict";
// Validate the EXACT staged asset manifest, not an independently guessed
// list; mock Pyodide only for path admission + raw JS transport.
const fs=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const {webcrypto}=require("node:crypto");
const [worker,bundle]=process.argv.slice(2);
const src=fs.readFileSync(worker,"utf8").replace('import {loadPyodide} from "./pyodide.mjs";','const loadPyodide=mockLoad;');
const real=JSON.parse(fs.readFileSync(bundle,"utf8"));
const modules=["prior_point_envelope.py","prior_dual_guard.py"];
assert(modules.every(x=>typeof real[x]==="string"&&real[x].length>0));
assert(!/JSON\.parse\(raw\)/.test(src));
async function boot(sources,checkRaw=false){
 const responses=[],writes=new Map(),globals=new Map(),calls=[];
 const py={FS:{mkdirTree(){},writeFile:(k,v)=>writes.set(k,v)},loadPackage:async()=>{},globals:{set:(k,v)=>globals.set(k,v),delete:k=>globals.delete(k)},runPython(code){
   if(code.startsWith("import json"))return;
   assert(code.includes("dispatch_raw("));calls.push(globals.get("_native_study_raw"));return JSON.stringify({ready:false,publish:false});
 }};
 const self={postMessage:r=>responses.push(r),close(){},location:{href:"file:///fake/risk-worker.js"}};
 vm.runInNewContext(src,{self,mockLoad:async()=>py,fetch:async()=>({ok:true,json:async()=>sources}),crypto:webcrypto,TextEncoder,performance:{now:()=>123.456},Date,Number,URL:(class{constructor(){this.href="file:///fake/"}})});
 await self.onmessage({data:{id:1,mode:"warm",raw:""}});
 const result=responses.at(-1).result;
 if(checkRaw){
   assert.equal(result.warm,true);assert.equal(writes.size,Object.keys(sources).length);
   for(const [k,v] of Object.entries(sources))assert.equal(writes.get(k),v);
   const raw='{"proof":{"reference_ns":1798781127300123456,"w1_ns":1798781127300987654}}';
   assert.notEqual(JSON.stringify(JSON.parse(raw)),raw);
   await self.onmessage({data:{id:2,mode:"initial",raw}});
   assert.equal(calls.at(-1),raw);assert.equal(globals.size,0);
 }
 return result;
}
(async()=>{
 await boot(real,true);
 for(const m of modules){const x={...real};delete x[m];const r=await boot(x);assert.equal(r.refused,true);assert.equal(r.reason,"Error: missing exact research sources");}
 for(const path of ["unapproved_extra.py","../prior_dual_guard.py","app/evil.file"]){const r=await boot({...real,[path]:"unapproved"});assert.equal(r.refused,true);assert.equal(r.reason,"Error: source path");}
 console.log("Exact staged manifest admitted; both required modules missing rejected; 3 unapproved paths rejected; untouched epoch-ns raw transport verified.");
})().catch(e=>{console.error(e);process.exitCode=1});
