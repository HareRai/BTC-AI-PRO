"use strict";
// Synthetic JS transport test only; separate exact bundled WASM replay
// proves the archived native source arithmetic. No market or real worker.
const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
const {webcrypto}=require("node:crypto");
const path=require("node:path");
const file=path.join(__dirname,"nts-rolling-worker.js");
const src=fs.readFileSync(file,"utf8").replace('import {loadPyodide} from "./pyodide.mjs";','const loadPyodide=mockLoad;');
assert(!/JSON\.parse\(raw\)/.test(src),"native raw JSON is never parsed numerically in JS");
const expected=["reference_clock.py","interval_study.py","receipt_replay.py","projection_study.py","market_projection_study.py","native_capture_replay.py","fixed_envelope_study.py","dual_continuous_study.py","rolling_native_receipt_study.py","rolling_reference_chain.py","web_monotonic_mapping_study.py","rolling_worker_protocol.py","exact_closed_cache.py",
 "closed_feed.py","live_core.py","live_observation.py","dual_observation.py","cross_period_coherence.py","live_replay.py","public_contract.py","public_fields.py","risk_inputs.py","shadow_eval.py","two_phase_eval.py","continuous_observation.py","closed_settlement_policy.py"];
const globals=new Map(),calls=[],responses=[];
const py={FS:{mkdirTree(){},writeFile(){}},loadPackage:async()=>{},globals:{set:(k,v)=>globals.set(k,v),delete:k=>globals.delete(k)},
 runPython(code){
   if(code.startsWith("import json"))return;
   assert(code.includes("dispatch_raw("));
   calls.push({mode:globals.get("_native_study_mode"),raw:globals.get("_native_study_raw"),meta:JSON.parse(globals.get("_native_study_metadata"))});
   let r={ready:false,publish:false};
   if(calls.at(-1).mode==="initial")r={...r,prefix_ok:true,phase:"prefix",session:1};
   return JSON.stringify(r);
 }};
const self={postMessage:r=>responses.push(r),close(){}};
vm.runInNewContext(src,{self,mockLoad:async()=>py,fetch:async()=>({ok:true,json:async()=>Object.fromEntries(expected.map(k=>[k,""]))}),
 crypto:webcrypto,TextEncoder,performance:{now:()=>123.456},Date,Number,URL:(class {constructor(){this.href="file:///fake/"}})});
self.location={href:"file:///fake/risk-worker.js"};
(async()=>{
 await self.onmessage({data:{id:1,mode:"warm",raw:""}});
 assert.equal(responses.at(-1).result.warm,true);
 const actual='{"phase":"prefix","packet":{"session":1},"proof":{"reference_ns":1798756244553123457,"w0_ns":1798756244553000067}}';
 assert.notEqual(JSON.stringify(JSON.parse(actual)),actual,"control demonstrates JS precision loss");
 await self.onmessage({data:{id:2,mode:"initial",raw:actual}});
 assert.equal(calls.at(-1).raw,actual);
 const rolling='{"serial":1,"data":{"proof":{"w1_ns":1798756244553999917}}}';
 await self.onmessage({data:{id:3,mode:"step",raw:rolling,before:123000,wall_before:1798756244553}});
 assert.equal(calls.at(-1).raw,rolling);assert.equal(calls.at(-1).meta.before,123000);
 const callback='{"serial":1,"after":124000,"wall_after":1798756244554}';
 await self.onmessage({data:{id:4,mode:"callback",raw:callback}});
 assert.equal(calls.at(-1).raw,callback);
 assert(calls.every(v=>typeof v.raw==="string"));
 assert.equal(globals.size,0);
 console.log("PASS exact 19-digit native receipt transport in initial, rolling and callback; synthetic JS gateway only.");
})().catch(e=>{console.error(e);process.exitCode=1;});
