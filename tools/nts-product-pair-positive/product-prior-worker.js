"use strict";
// DISPOSABLE SYNTHETIC POSITIVE TRANSPORT TEST ONLY. Never a product worker.
// Explicit synthetic original fixture, no actual source/market proof or user profile.
// Actual original engine source files remain byte-identical to normal bundle.
import {loadPyodide} from "./pyodide.mjs";
const extra=new Set(["reference_clock.py","interval_study.py","receipt_replay.py","projection_study.py","market_projection_study.py","native_capture_replay.py","fixed_envelope_study.py","dual_continuous_study.py","rolling_native_receipt_study.py","rolling_reference_chain.py","web_monotonic_mapping_study.py","product_rolling_worker_base.py","product_prior_worker.py","product_private_pair_worker.py","synthetic_pair_exercise.py","synthetic_pair_fixture.py","private_profile_contract.py","dual_display_contract.py","exact_closed_cache.py","prior_point_envelope.py","prior_dual_guard.py"]);
const original=new Set(["closed_feed.py","live_core.py","live_observation.py","dual_observation.py","cross_period_coherence.py","live_replay.py","public_contract.py","public_fields.py","risk_inputs.py","shadow_eval.py","two_phase_eval.py","continuous_observation.py","closed_settlement_policy.py"]);
const context=crypto.randomUUID();
let runtime,py,busy=false,dead=false,callId=0;
async function boot(){
  const p=await loadPyodide({indexURL:new URL("./",self.location.href).href});
  await p.loadPackage("pydantic");
  const response=await fetch("risk-subset.json",{credentials:"omit",redirect:"error"});
  if(!response.ok)throw Error("lab bundle unavailable");
  const sources=await response.json();
  if(Object.hasOwn(sources,"rolling_worker_protocol.py"))throw Error("forbidden fixture worker");
  if(![...extra,...original].every(x=>Object.hasOwn(sources,x)))throw Error("missing exact research sources");
  for(const [name,source] of Object.entries(sources)){
    if(!extra.has(name)&&!original.has(name)&&!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(name))throw Error("source path");
    if(name.includes("/"))p.FS.mkdirTree(name.slice(0,name.lastIndexOf("/")));
    p.FS.writeFile(name,source);
  }
  p.runPython("import json\nfrom product_private_pair_worker import ProductPairWorkerStudy\nfrom synthetic_pair_exercise import dispatch_fixture\n_study=ProductPairWorkerStudy()");
  return p;
}
function runRaw(mode,raw,metadata){
  // Preserve the native UTF-8 JSON envelope byte-for-byte until Python
  // parses it. Authenticated epoch nanosecond values exceed 2^53; a JS
  // JSON.parse/stringify round trip silently destroys their exact proof.
  py.globals.set("_native_study_raw",raw);
  py.globals.set("_native_study_mode",mode);
  py.globals.set("_native_study_metadata",JSON.stringify(metadata));
  try{return JSON.parse(py.runPython("json.dumps(dispatch_fixture(_study,_native_study_mode,_native_study_raw,json.loads(_native_study_metadata)),ensure_ascii=False,allow_nan=False)"));}
  finally{for(const k of ["_native_study_raw","_native_study_mode","_native_study_metadata"])py.globals.delete(k);}
}
async function digest(s){
  const b=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,"0")).join("");
}
self.onmessage=async e=>{
  const {id,mode,raw,before,wall_before,revision,owner_generation}=e.data??{};
  if(dead)return;
  try{
    if(busy||!Number.isSafeInteger(id)||id!==callId+1)throw Error("exact serial");
    busy=true;callId=id;
    let result;
    if(mode==="warm"){
      if(runtime)throw Error("duplicate warm");
      runtime=boot();py=await runtime;
      result={warm:true,ready:false,publish:false};
    }else{
      if(!py||typeof raw!=="string"||raw.length>12*1024*1024)throw Error("raw envelope size or worker not warm");
      if(mode==="configure_explicit"){
        if(![revision,owner_generation].every(Number.isSafeInteger))throw Error("native profile revision");
        result=runRaw(mode,raw,{revision,owner_generation});
      }else if(mode==="take_frozen"||mode==="revoke"||mode==="take_native_pair"){
        result=runRaw(mode,raw,{});
      }else if(mode==="probe"){
        result={context,performance_us:Math.floor(performance.now()*1000),wall:Date.now(),ready:false,publish:false};
      }else if(mode==="calibrate"){
        result=runRaw("calibrate",raw,{context});
      }else if(mode==="initial"){
        result=runRaw("initial",raw,{});
        result={...result,sha256:await digest(raw)};
      }else if(["step","prepare","finalize"].includes(mode)){
        const at={context,perf:Math.floor(performance.now()*1000),wall:Date.now(),before,wall_before};
        if(![at.perf,at.wall,before,wall_before].every(Number.isSafeInteger))throw Error("invalid worker clock metadata");
        result=runRaw(mode,raw,at);
        result={...result,web:at,sha256:await digest(raw)};
      }else if(mode==="callback"){
        result=runRaw("callback",raw,{});
      }else throw Error("mode unavailable in isolated worker");
    }
    const pairMode=mode==="take_native_pair";
    if(result.ready!==false||result.publish!==false||JSON.stringify(result).length>(pairMode?512*1024:8192))throw Error("forbidden worker receipt");
    if(pairMode&&result.refused!==true){
      if(Object.keys(result).length!==4||result.private_only!==true||typeof result.pair_raw!=="string"||result.pair_raw.length<1||result.pair_raw.length>240000)throw Error("private pair envelope");
    }else if(Object.hasOwn(result,"pair_raw")||Object.hasOwn(result,"private_only"))throw Error("forbidden private pair");
    busy=false;self.postMessage({id,result});
    if(result.refused===true){dead=true;self.close();}
  }catch(error){
    const reason=mode==="warm"&&["source path","missing exact research sources","forbidden fixture worker","lab bundle unavailable"].includes(error?.message)
      ?error.message:(mode==="warm"?"product worker boot refused":"product worker transport refused");
    dead=true;self.postMessage({id,result:{ready:false,publish:false,refused:true,reason}});self.close();
  }
};
