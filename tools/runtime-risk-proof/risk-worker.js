"use strict";
import {loadPyodide} from "./pyodide.mjs";
const TOP=new Set(["closed_feed.py","live_core.py","live_observation.py","dual_observation.py","cross_period_coherence.py","live_replay.py","public_contract.py","public_fields.py","risk_inputs.py","shadow_eval.py","two_phase_eval.py","continuous_observation.py","closed_settlement_policy.py"]);
let runtime,activeId,stage="idle",lastRollingWall,lastRollingSerial=0,serialMode;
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
// Foreground continuation protocol. The worker never publishes a strategy;
// only an exact serial-native finalization can return a private rollback
// payload; all other replies contain bounded state and public refresh names.
const initialGateDetail=/^(?:PACKET|FRAME|PERIODS|ACK|PAIR_(?:1m|5m|15m|30m|1h|4h|1d|1w)_(?:SHAPE|CLOCK|COUNT|ROWS|MISMATCH|BOUNDARY|NUMBER|GAP|OTHER|ACK|ROLLOVER)|RISK_(?:MISSING|CONTRACTS|PREMIUM|FUNDING)|MARKET_(?:COHERENCE|STALE|GAP|RECOVERING|QUOTE_HISTORY|LIMITED|QUOTE_AMBIGUITY|QUOTE_FUTURE|QUOTE_OLD|HEARTBEAT_STALE|OTHER)|INSPECTION(?:_(?:VOLUME|PROFILE|CONTRACTS|PREMIUM|FUNDING|VIEW))?|UNKNOWN)$/;
const rollingStepDiagnostic=/^(?:READY|MARKET_(?:QUOTE_AMBIGUITY|COHERENCE|STALE|GAP|RECOVERING|QUOTE_HISTORY|LIMITED|OTHER|HEARTBEAT_STALE|QUOTE_FUTURE|QUOTE_OLD)|RISK_(?:SESSION|STALE|ROLLOVER|MARKET|PROFILE|OTHER))$/;
const needsAllowed=new Set(["period:1m","period:5m","period:15m","period:30m","period:1h","period:4h","period:1d","period:1w","risk:contracts","risk:premiumIndex","risk:fundingRate"]);
const analysisReasons=new Set(["关键周期冲突","行情或结构变化","无合格候选或风控拒绝","独立风控验证未通过","候选通过独立校验，尚未发布",
  ...["1m","5m","15m","30m","1h","4h","1d","1w"].map(k=>k+" 极端波动")]);
function validAnalysis(v,at){
  return v&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===5&&
    Number.isSafeInteger(v.at)&&v.at===at&&Number.isSafeInteger(v.as_of)&&v.at-v.as_of>=0&&v.at-v.as_of<=8000&&
    analysisReasons.has(v.reason)&&Array.isArray(v.periods)&&v.periods.length===8&&v.periods.every(d=>[-1,0,1].includes(d))&&
    Array.isArray(v.families)&&v.families.length===6&&v.families.every(d=>[0,1,2].includes(d));
}
async function rolling(id,mode,packet,periods,profile,serial){
  if(mode==="rolling_close"){
    self.close();return;
  }
  const start=mode==="rolling_start",step=mode==="rolling_step";
  if(start?!["idle","warming","warmed"].includes(stage):stage!=="rolling")throw Error();
  if(start)serialMode=serial!==undefined;
  if(serialMode!==(serial!==undefined)||(serialMode&&(!Number.isSafeInteger(serial)||serial!==lastRollingSerial+1)))throw Error();
  if(serialMode)lastRollingSerial=serial;
  const serialReceipt=serialMode?{serial}:{};
  if(start&&(!profile||typeof profile!=="object"||Array.isArray(profile)||JSON.stringify(profile).length>4096))throw Error();
  if((start||step)&&(!packet||!Number.isSafeInteger(packet.wall)||!Array.isArray(packet.frames)))throw Error();
  stage="rolling-working";
  const py=await runtime;
  const at=Date.now();
  const fresh=(wall,limit)=>Number.isSafeInteger(wall)&&Date.now()>=wall&&Date.now()-wall<=limit;
  if(start?!fresh(packet.wall,15000):step?!fresh(packet.wall,2000):!fresh(lastRollingWall,2000))throw Error();
  let code;
  if(start)code="import json\nfrom continuous_observation import ContinuousObservation\n_d=json.loads(_rolling_input)\n_roll=ContinuousObservation(dual=_d['packet'].get('admissionMode')=='closed-dual-v1')\n_r=_roll.start(_d['packet'],_d['periods'],_d['profile'])\njson.dumps(dict(_r,accepted=_roll.observation is not None,next_frame=_roll.next_frame),ensure_ascii=False,allow_nan=False)";
  else if(step)code="import json\n_d=json.loads(_rolling_input)\n_r=_roll.step(_d['packet'],_d['at'])\njson.dumps(dict(_r,accepted=_roll.observation is not None,next_frame=_roll.next_frame),ensure_ascii=False,allow_nan=False)";
  else {
    const method={rolling_shadow:"shadow",rolling_prepare:"prepare_private",rolling_finalize:"finalize_private"}[mode];
    if(!method)throw Error();
    code=mode==="rolling_finalize"&&serialMode
      ?"import json\nfrom two_phase_eval import analysis_snapshot\n_d=json.loads(_rolling_input)\n_prior=_roll.prepared\n_r=_roll.finalize_private(_d['at'])\n_view=analysis_snapshot(_prior,_r,_d['at'])\ndel _prior\njson.dumps(dict(_r,analysis=_view) if _view is not None else _r,ensure_ascii=False,allow_nan=False,default=str)"
      :"import json\n_d=json.loads(_rolling_input)\njson.dumps(_roll."+method+"(_d['at']),ensure_ascii=False,allow_nan=False,default=str)";
  }
  py.globals.set("_rolling_input",JSON.stringify({packet,periods,profile,at}));
  let result;
  try{result=JSON.parse(py.runPython(code));}
  finally{py.globals.delete("_rolling_input");}
  if(result.publish!==false||typeof result.ready!=="boolean")throw Error();
  if(start||step){
    if(start&&result.accepted!==true&&serialMode){
      const codes={"initial REST pacing":"INITIAL_REST_PACING","initial REST clock/budget":"INITIAL_REST_CLOCK",
        "initial strict admission failed":"INITIAL_STRICT_GATE","initial clock":"INITIAL_CLOCK",
        "admission mode mismatch":"INITIAL_MODE","initial protocol":"INITIAL_PROTOCOL"};
      const reason=Object.hasOwn(codes,result.reason)?codes[result.reason]:"INITIAL_PROTOCOL";
      const diagnostic=reason==="INITIAL_STRICT_GATE"?(typeof result.diagnostic==="string"&&result.diagnostic.trim()===result.diagnostic&&initialGateDetail.test(result.diagnostic)?result.diagnostic:"UNKNOWN"):undefined;
      self.postMessage({id,serial,stage:"failed",reason,publish:false,...(diagnostic?{diagnostic}:{})});
      self.close();return;
    }
    const next=start?packet.frames.length:packet.first+packet.frames.length;
    if(result.accepted!==true||!Number.isSafeInteger(next)||result.next_frame!==next||
      (start&&(result.ready!==false||!fresh(packet.wall,15000)))||(step&&!fresh(packet.wall,2000)))throw Error();
    if(step){
      if(!Array.isArray(result.needs)||result.needs.length>11||
         new Set(result.needs).size!==result.needs.length||!result.needs.every(x=>needsAllowed.has(x)))throw Error();
      if(typeof result.diagnostic!=="string"||!rollingStepDiagnostic.test(result.diagnostic)||
         (result.diagnostic==="READY")!==result.ready)throw Error();
      lastRollingWall=packet.wall;
    }
    let volume_recovery;
    if(start&&Object.hasOwn(packet,"volumeRecovery")){
      const proof=result.volume_recovery, openings=packet.volumeRecovery.map(x=>x.period+":"+x.open);
      if(!serialMode||!proof||Object.keys(proof).length!==2||!Array.isArray(proof.confirmed)||!Array.isArray(proof.outside))throw Error();
      const values=[...proof.confirmed,...proof.outside];
      if(values.length!==openings.length||new Set(values).size!==values.length||
         !values.every(n=>typeof n==="string"&&openings.includes(n)))throw Error();
      volume_recovery={confirmed:proof.confirmed,outside:proof.outside};
    }else if(Object.hasOwn(result,"volume_recovery"))throw Error();
    self.postMessage({id,...serialReceipt,stage:start?"rolling-started":"rolling-batch",accepted:true,
      next_frame:next,ready:result.ready,publish:false,...(step?{needs:result.needs,...(serialMode?{diagnostic:result.diagnostic,observed_wall:at}:{})}:{}),
      ...(volume_recovery?{volume_recovery}:{})});
  }else{
    if(result.ready!==false||!fresh(lastRollingWall,2000))throw Error();
    if(mode==="rolling_shadow"){
      const count=result.evaluated_families;
      if(!(count===undefined||Number.isInteger(count)&&count>=0&&count<=6))throw Error();
      self.postMessage({id,...serialReceipt,stage:"rolling-shadow",evaluated_families:count??0,ready:false,publish:false});
    }else if(mode==="rolling_prepare"){
      if(typeof result.prepared!=="boolean")throw Error();
      self.postMessage({id,...serialReceipt,stage:"rolling-prepared",prepared:result.prepared,ready:false,publish:false});
    }else{
      const passed=result.independent_candidate;
      const analysis=result.analysis;
      if(analysis!==undefined&&(!serialMode||typeof passed!=="boolean"||!validAnalysis(analysis,at)))throw Error();
      if(passed!==undefined&&typeof passed!=="boolean")throw Error();
      let rehearsal;
      if(passed===true&&serialMode){
        const v=result.rehearsal;
        const object=x=>x&&typeof x==="object"&&!Array.isArray(x);
        if(!object(v)||Object.keys(v).length!==4||!object(v.ticket)||!object(v.limits)||!object(v.quote)||
          !Number.isSafeInteger(v.at)||v.at!==at||JSON.stringify(v).length>120000)throw Error();
        rehearsal={ticket:v.ticket,limits:v.limits,quote:v.quote,at:v.at};
      }
      self.postMessage({id,...serialReceipt,stage:"rolling-finalized",decision_completed:typeof passed==="boolean",independent_candidate:passed===true,ready:false,publish:false,
        ...(rehearsal?{rehearsal}:{}),...(analysis?{analysis}:{})});
    }
  }
  stage="rolling";
}
self.onmessage=async e=>{
  const {id,mode="shadow",packet,periods,profile,serial}=e.data??{};
  try{
    if(!Number.isSafeInteger(id)||!["warm","shadow","prepare","finalize","rolling_start","rolling_step","rolling_shadow","rolling_prepare","rolling_finalize","rolling_close"].includes(mode))throw Error();
    if(activeId===undefined)activeId=id;
    if(activeId!==id)throw Error();
    if(!runtime)runtime=boot();
    if(mode.startsWith("rolling_")){await rolling(id,mode,packet,periods,profile,serial);return;}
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
