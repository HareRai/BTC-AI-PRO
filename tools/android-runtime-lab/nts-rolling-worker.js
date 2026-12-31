"use strict";
// Disposable lab asset substituted ONLY in explicit ntsrollinglab build.
// Actual original engine source files remain byte-identical to normal bundle.
import {loadPyodide} from "./pyodide.mjs";
const extra=new Set(["reference_clock.py","interval_study.py","receipt_replay.py","projection_study.py","market_projection_study.py","native_capture_replay.py","fixed_envelope_study.py","dual_continuous_study.py","rolling_native_receipt_study.py","rolling_reference_chain.py","web_monotonic_mapping_study.py","rolling_worker_protocol.py"]);
const original=new Set(["closed_feed.py","live_core.py","live_observation.py","dual_observation.py","cross_period_coherence.py","live_replay.py","public_contract.py","public_fields.py","risk_inputs.py","shadow_eval.py","two_phase_eval.py","continuous_observation.py","closed_settlement_policy.py"]);
const context=crypto.randomUUID();
let runtime,py,busy=false,dead=false,callId=0;
async function boot(){
  const p=await loadPyodide({indexURL:new URL("./",self.location.href).href});
  await p.loadPackage("pydantic");
  const response=await fetch("risk-subset.json",{credentials:"omit",redirect:"error"});
  if(!response.ok)throw Error("lab bundle unavailable");
  const sources=await response.json();
  if(![...extra,...original].every(x=>Object.hasOwn(sources,x)))throw Error("missing exact research sources");
  for(const [name,source] of Object.entries(sources)){
    if(!extra.has(name)&&!original.has(name)&&!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(name))throw Error("source path");
    if(name.includes("/"))p.FS.mkdirTree(name.slice(0,name.lastIndexOf("/")));
    p.FS.writeFile(name,source);
  }
  p.runPython("import json\nfrom rolling_worker_protocol import RollingWorkerStudy\n_study=RollingWorkerStudy()");
  return p;
}
function run(method,data){
  py.globals.set("_native_study_input",JSON.stringify(data));
  try{return JSON.parse(py.runPython("json.dumps(_study."+method+"(*json.loads(_native_study_input)),ensure_ascii=False,allow_nan=False)"));}
  finally{py.globals.delete("_native_study_input");}
}
async function digest(s){
  const b=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,"0")).join("");
}
self.onmessage=async e=>{
  const {id,mode,raw,before,wall_before}=e.data??{};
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
      if(mode==="probe"){
        result={context,performance_us:Math.floor(performance.now()*1000),wall:Date.now(),ready:false,publish:false};
      }else if(mode==="calibrate"){
        result=run("calibrate",[JSON.parse(raw),context]);
      }else if(mode==="initial"){
        const decoded=JSON.parse(raw);
        result=run("initial",[decoded]);
        result={...result,sha256:await digest(raw),phase:decoded.phase,session:decoded.packet.session};
      }else if(["step","prepare","finalize"].includes(mode)){
        const at={context,perf:Math.floor(performance.now()*1000),wall:Date.now(),before,wall_before};
        const d=JSON.parse(raw);result=run("evaluate",[mode,d.serial,d.data,at]);
        result={...result,web:at,sha256:await digest(raw)};
      }else if(mode==="callback"){
        const d=JSON.parse(raw);result=run("callback",[d.serial,d.after,d.wall_after]);
      }else throw Error("mode unavailable in isolated worker");
    }
    if(result.ready!==false||result.publish!==false||JSON.stringify(result).length>8192)throw Error("forbidden worker receipt");
    busy=false;self.postMessage({id,result});
  }catch(error){
    dead=true;self.postMessage({id,result:{ready:false,publish:false,refused:true,reason:String(error).slice(0,180)}});self.close();
  }
};
