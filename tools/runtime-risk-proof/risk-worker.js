"use strict";
// Local worker has no native bridge. Its CSP allows only bundled assets.
// It is created for one explicitly selected reference draft and terminated by the UI.
import {loadPyodide} from "./pyodide.mjs";
const TOP=new Set(["closed_feed.py","live_core.py","live_observation.py","live_replay.py","public_contract.py","public_fields.py","risk_inputs.py","shadow_eval.py"]);
let used=false;
self.onmessage=async e=>{
  if(used)return;
  used=true;
  const {id,packet,periods,profile}=e.data??{};
  try{
    if(!Number.isSafeInteger(id)||!profile||typeof profile!=="object"||Array.isArray(profile)||
      JSON.stringify(profile).length>4096)throw Error("profile shape");
    const py=await loadPyodide({indexURL:new URL("./",self.location.href).href});
    // The wheel set is hash-verified during the build; no online package resolution.
    await py.loadPackage("pydantic");
    const res=await fetch("risk-subset.json",{credentials:"omit",redirect:"error"});
    if(!res.ok)throw Error("missing risk sources");
    for(const [path,source] of Object.entries(await res.json())){
      if(!TOP.has(path)&&!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(path))throw Error("source path");
      if(path.includes("/"))py.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
      py.FS.writeFile(path,source);
    }
    py.globals.set("_readonly_input",JSON.stringify({packet,periods,profile}));
    const result=JSON.parse(py.runPython(
      "import json\nfrom live_replay import check_live_recording\n_d=json.loads(_readonly_input)\njson.dumps(check_live_recording(_d['packet'],_d['periods'],_d['profile']),ensure_ascii=False,allow_nan=False)"
    ));
    py.globals.delete("_readonly_input");
    // Send only fixed diagnostic codes. Never send a strategy, prices, risk
    // quantities, input profile, exceptions or arbitrary model text back.
    const shadow=result.shadow;
    const allowed=new Set(["未配置或配置无效","行情准入未通过","风险输入未通过","无合格候选或风控拒绝","影子候选校验通过但未发布","影子计算异常"]);
    const state=shadow?.state;
    if(result.publish!==false||!allowed.has(state))throw Error("invalid shadow result");
    self.postMessage({id,state,publish:false});
  }catch{
    self.postMessage({id,state:"影子计算异常",publish:false});
  }
  self.close();
};
