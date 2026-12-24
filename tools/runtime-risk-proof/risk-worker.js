"use strict";
import {loadPyodide} from "./pyodide.mjs";
const TOP=new Set(["closed_feed.py","live_core.py","live_observation.py","live_replay.py","public_contract.py","public_fields.py","risk_inputs.py","shadow_eval.py","two_phase_eval.py"]);
let runtime,activeId,stage="idle";
const states=new Set(["未配置或配置无效","行情准入未通过","风险输入未通过","无合格候选或风控拒绝",
  "影子候选校验通过但未发布","影子计算异常","等待第二次实时核验","已确认行情分析无效","参考方案或计算条件无效",
  "未取得首次核验","会话、历史或风险证据变化","证据结构异常","第二次行情准入未通过","二次风险复核无效",
  "行情或结构变化","独立风控验证未通过","候选通过二次独立校验"]);
async function boot(){
  const py=await loadPyodide({indexURL:new URL("./",self.location.href).href});
  await py.loadPackage("pydantic");
  const res=await fetch("risk-subset.json",{credentials:"omit",redirect:"error"});
  if(!res.ok)throw Error("missing risk sources");
  for(const [path,source] of Object.entries(await res.json())){
    if(!TOP.has(path)&&!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(path))throw Error("source path");
    if(path.includes("/"))py.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
    py.FS.writeFile(path,source);
  }
  return py;
}
function fail(id){
  self.postMessage({id,stage:"failed",state:"影子计算异常",publish:false});
  self.close();
}
self.onmessage=async e=>{
  const {id,mode="shadow",packet,periods,profile}=e.data??{};
  try{
    if(!Number.isSafeInteger(id)||!["warm","shadow","prepare","finalize"].includes(mode))throw Error();
    if(activeId===undefined)activeId=id;
    if(activeId!==id)throw Error();
    if(!runtime)runtime=boot();
    if(mode==="warm"){
      if(stage!=="idle")throw Error();
      stage="warming";await runtime;if(stage==="warming")stage="warmed";return;
    }
    const prior=stage;
    if(mode==="finalize"?prior!=="prepared":!["idle","warming","warmed"].includes(prior))throw Error();
    stage="working";
    if(mode!=="finalize"&&(!profile||typeof profile!=="object"||Array.isArray(profile)||JSON.stringify(profile).length>4096))throw Error();
    const py=await runtime;
    py.globals.set("_readonly_input",JSON.stringify({packet,periods,profile}));
    let code;
    if(mode==="shadow")code="import json\nfrom live_replay import check_live_recording\n_d=json.loads(_readonly_input)\njson.dumps(check_live_recording(_d['packet'],_d['periods'],_d['profile']),ensure_ascii=False,allow_nan=False)";
    else if(mode==="prepare")code="import json\nfrom two_phase_eval import TwoPhase\n_tx=TwoPhase()\n_d=json.loads(_readonly_input)\njson.dumps(_tx.prepare(_d['packet'],_d['periods'],_d['profile']),ensure_ascii=False,allow_nan=False)";
    else code="import json\n_d=json.loads(_readonly_input)\njson.dumps(_tx.finalize(_d['packet'],_d['periods']),ensure_ascii=False,allow_nan=False,default=str)";
    const result=JSON.parse(py.runPython(code));
    py.globals.delete("_readonly_input");
    const state=mode==="shadow"?result.shadow?.state:result.state;
    if(result.publish!==false||!states.has(state))throw Error();
    if(mode==="prepare"&&state==="等待第二次实时核验"){
      stage="prepared";self.postMessage({id,stage,state,publish:false});return;
    }
    let rehearsal;
    if(mode==="finalize"&&state==="候选通过二次独立校验"){
      // Never rendered. Only native can take this one-use, bounded result to a rollback transaction.
      rehearsal={ticket:result.ticket,limits:result.limits,quote:result.quote,at:result.at};
      if(!rehearsal.ticket||!rehearsal.limits||!rehearsal.quote||
        !Number.isSafeInteger(rehearsal.at)||JSON.stringify(rehearsal).length>120000)throw Error();
    }
    self.postMessage({id,stage:"done",state,publish:false,...(rehearsal?{rehearsal}:{})});
    stage="done";
  }catch{fail(id);return;}
  self.close();
};
