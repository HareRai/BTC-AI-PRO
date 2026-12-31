"use strict";
// This script is bundled only into the integrated private app-assets page.
// It consumes native-supplied, bounded captured evidence; cannot fetch network.
const livePanel=document.querySelector("#live-diagnostic");
let liveEvidence,riskWorker,riskTimer,handshake,liveReceipt,prefixEvidence,prefixReceipt,referenceRun,rollingRun;
// Terminal UI receipt only: no prices, private rehearsal payloads, or new
// authority. The native header can display this even on a short screen.
function reportCapture(id,text){
  livePanel.textContent=text;
  liveReceipt={id,text:String(text).slice(0,600)};
}
window.liveDiagnosticReceipt=id=>liveReceipt?.id===id?liveReceipt.text:null;
const riskPanel=document.querySelector("#risk-shadow");
function stopRisk(){
  clearTimeout(riskTimer);
  if(riskWorker)riskWorker.terminate();
  riskWorker=undefined;
  handshake=undefined;
}
function resetRisk(){
  stopRisk();
  riskPanel.textContent="未选择参考方案，未运行；不发布真实策略。";
}
function evaluateShadow(id,packet,periods,profile){
  stopRisk();
  riskPanel.textContent="正在使用本次明确选择的参考方案进行只读影子核验…";
  try{
    const w=new Worker("risk-worker.js",{type:"module"});
    riskWorker=w;
    riskTimer=setTimeout(()=>{
      if(riskWorker!==w)return;
      stopRisk();riskPanel.textContent="影子计算超时，未发布策略。";
    },30000);
    w.onmessage=e=>{
      if(riskWorker!==w||e.data?.id!==id||e.data?.publish!==false)return;
      const states=new Set(["未配置或配置无效","行情准入未通过","风险输入未通过","无合格候选或风控拒绝","影子候选校验通过但未发布","影子计算异常"]);
      riskPanel.textContent=states.has(e.data.state)?"采集时影子核验："+e.data.state+"。真实策略发布仍关闭。":"影子核验结果无效，未发布策略。";
      stopRisk();
    };
    w.onerror=()=>{
      if(riskWorker!==w)return;
      stopRisk();riskPanel.textContent="本地风险引擎不可用，未发布策略；收盘观察不受影响。";
    };
    w.postMessage({id,packet,periods,profile});
  }catch{
    stopRisk();riskPanel.textContent="本地影子核验未启动，未发布策略。";
  }
}
function startHandshake(id){
  stopRisk();
  try{
    const w=new Worker("risk-worker.js",{type:"module"});
    riskWorker=w;
    handshake={id,phase:"working",worker:w,finalChunks:null,rehearsal:null};
    w.onmessage=e=>{
      if(riskWorker!==w||handshake?.id!==id||e.data?.id!==id||e.data?.publish!==false)return;
      if(e.data.stage==="prepared"&&e.data.state==="等待第二次实时核验"){
        handshake.phase="prepared";riskPanel.textContent="初次核验通过，等待同连接第二次核验。";
      }else if(e.data.stage==="done"){
        const st=e.data.state;
        const allowed=new Set(["未配置或配置无效","行情准入未通过","风险输入未通过","无合格候选或风控拒绝",
          "已确认行情分析无效","参考方案或计算条件无效","未取得首次核验","会话、历史或风险证据变化",
          "证据结构异常","第二次行情准入未通过","二次风险复核无效","行情或结构变化","独立风控验证未通过","候选通过二次独立校验"]);
        if(!allowed.has(st)){handshake.phase="failed";return;}
        const r=e.data.rehearsal;
        if(st==="候选通过二次独立校验"){
          if(!r||typeof r!=="object"||JSON.stringify(r).length>120000){handshake.phase="failed";return;}
          handshake.rehearsal=r;
        }
        handshake.phase="done";
        riskPanel.textContent="同连接影子核验："+st+"。未发布真实策略。";
      }else{
        handshake.phase="failed";riskPanel.textContent="本地风控核验失败，未发布策略。";
      }
    };
    w.onerror=()=>{if(handshake?.id===id){handshake.phase="failed";riskPanel.textContent="本地风险引擎不可用，未发布策略。";}};
    w.postMessage({mode:"warm",id});
  }catch{stopRisk();riskPanel.textContent="本地风险引擎未启动。";}
}
window.liveHandshakeState=id=>handshake?.id===id?handshake.phase:"failed";
window.beginLiveFinalize=id=>{
  if(handshake?.id!==id||handshake.phase!=="prepared")return;
  handshake.phase="working";
  handshake.finalChunks={id,chunks:[],size:0,total:null};
};
function chunkInto(state,id,index,total,chunk){
  if(!state||state.id!==id)return false;
  if(!Number.isInteger(total)||total<1||total>512||index!==state.chunks.length||
    (state.total!==null&&state.total!==total)||typeof chunk!=="string"||
    chunk.length>32768||state.size+chunk.length>16*1024*1024||
    !/^[A-Za-z0-9+/=]+$/.test(chunk))return false;
  state.total=total;state.chunks.push(chunk);state.size+=chunk.length;return true;
}
function readChunks(state){
  if(!state||state.total!==state.chunks.length)throw Error("chunks");
  const bytes=Uint8Array.from(atob(state.chunks.join("")),x=>x.charCodeAt(0));
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
window.pushLiveFinalizeChunk=(id,index,total,chunk)=>{
  if(handshake?.id===id&&!chunkInto(handshake.finalChunks,id,index,total,chunk))handshake.phase="failed";
};
window.finishLiveFinalize=id=>{
  if(handshake?.id!==id||handshake.phase!=="working")return;
  try{
    const packet=readChunks(handshake.finalChunks);handshake.finalChunks=null;
    if(activeFeed?.id!==id||!Number.isSafeInteger(packet.wall)||packet.wall>Date.now()||Date.now()-packet.wall>10000)throw Error();
    handshake.worker.postMessage({id,mode:"finalize",packet,periods:activeFeed.periods});
  }catch{handshake.phase="failed";}
};
window.takePrivateRehearsal=id=>{
  if(handshake?.id!==id||handshake.phase!=="done")return null;
  const rehearsal=handshake.rehearsal;
  handshake.rehearsal=null;
  return rehearsal?JSON.stringify(rehearsal):null;
};
window.finishNativeRehearsal=(id,state)=>{
  if(handshake?.id!==id)return;
  const allowed=new Set(["无候选或已阻断","私有事务回滚演练通过","私有累计风控拒绝","行情或会话已变化","核验超时或失败"]);
  stopRisk();
  riskPanel.textContent+="\n"+(allowed.has(state)?"采集结束："+state:"核验失败")+"。未发布真实策略。";
  reportCapture(id,livePanel.textContent+"\n本次同连接核验已结束，连接关闭。"+ 
    (allowed.has(state)?"\n"+state:"\n核验失败")+"。未发布真实策略。");
};
const previousBegin=window.beginClosedFeed;
window.beginClosedFeed=id=>{stopRollingPane();previousBegin(id);liveEvidence=undefined;liveReceipt=undefined;prefixEvidence=undefined;prefixReceipt=undefined;referenceRun=undefined;resetRisk();livePanel.textContent="未进行实时准入核验。";};
window.markClosedRecovery=id=>{
  if(activeFeed?.id!==id)return;
  livePanel.textContent="实时准入未通过；仅进行独立收盘历史复核，不发布策略。";
};
const previousCancel=window.cancelClosedFeed;
window.cancelClosedFeed=()=>{
  stopRollingPane();
  previousCancel();
  liveEvidence=undefined;
  liveReceipt=undefined;
  prefixEvidence=undefined;prefixReceipt=undefined;referenceRun=undefined;
  resetRisk();
  livePanel.textContent="未进行实时准入核验。";
};
window.beginLiveEvidence=(id,profileText="",hold=false,reference=false,continuous=false)=>{
  let profile;
  if(typeof profileText==="string"&&profileText.length>0&&profileText.length<=4096){
    try{const p=JSON.parse(profileText);if(p&&typeof p==="object"&&!Array.isArray(p))profile=p;}catch{}
  }
  liveReceipt=undefined;
  prefixEvidence=undefined;prefixReceipt=undefined;
  liveEvidence={id,chunks:[],size:0,total:null,profile,hold:hold===true&&!!profile};
  referenceRun=reference===true&&!profile&&!hold?{id,used:false}:undefined;
  if(continuous===true){
    liveEvidence.hold=false;
    startRollingPane(id,profile);
  }else if(liveEvidence.hold)startHandshake(id);
  livePanel.textContent="正在核验同一会话的逐笔成交、八周期订阅及收盘数据。";
};
// Advisory budget gate, separate from the full evidence and strategy worker.
// A successful prefix NEVER marks the market or strategy ready.
window.beginLivePrefix=(id,referenceText=null)=>{
  if(liveEvidence?.id!==id||activeFeed?.id!==id||prefixEvidence||prefixReceipt)return;
  let proof;
  if(referenceRun?.id===id&&typeof referenceText==="string"&&referenceText.length<=8192){
    try{proof=JSON.parse(referenceText)}catch{}
  }
  prefixEvidence={id,chunks:[],size:0,total:null,proof};
};
window.pushLivePrefixChunk=(id,index,total,chunk)=>{
  if(prefixEvidence?.id!==id)return;
  if(!chunkInto(prefixEvidence,id,index,total,chunk)){
    prefixEvidence=undefined;prefixReceipt={id,text:"初始消息证据缺失或越界"};
  }
};
window.finishLivePrefix=id=>{
  const state=prefixEvidence;
  if(state?.id!==id)return;
  prefixEvidence=undefined;
  let installed=false;
  try{
    if(!pythonRuntime||liveEvidence?.id!==id||activeFeed?.id!==id)throw Error();
    const packet=readChunks(state);
    if(!Number.isSafeInteger(packet.wall)||packet.wall>Date.now()||Date.now()-packet.wall>6000)throw Error();
    pythonRuntime.globals.set("_prefix_native_text",JSON.stringify(packet));installed=true;
    const output=JSON.parse(pythonRuntime.runPython(
      "import json\nfrom live_replay import check_live_prefix\njson.dumps(check_live_prefix(json.loads(_prefix_native_text)),ensure_ascii=False,allow_nan=False)"
    ));
    if(output.publish!==false||output.ready!==false||typeof output.prefix_ok!=="boolean"||
        typeof output.reason!=="string"||output.reason.length>120)throw Error();
    prefixReceipt={id,text:output.prefix_ok?"继续读取":output.reason};
    // Never override the raw refusal with readiness. For this explicit
    // clock-reference run only, bounded public acquisition may proceed if
    // the original denial was solely the aligned future K-line timestamp
    // and both conditional replay bounds agree. The full post proof is
    // mandatory before the separate historical diagnostic can pass.
    if(!output.prefix_ok&&referenceRun?.id===id&&state.proof&&
      /^第 [1-9][0-9]{0,3} 条WebSocket消息核验失败 · K线时间不在周期边界或晚于接收时间 · (?:1m|5m|15m|30m|1h|4h|1d|1w) 开盘[0-9]{13} 接收[0-9]{13} 周期偏0ms 超前[1-9][0-9]{0,3}ms$/.test(output.reason)){
      const checked=clockReferenceReplay(packet,null,state.proof,false);
      if(checked?.collection_allowed===true&&checked.conditional_historical===false&&checked.ready===false&&checked.publish===false&&Date.now()-packet.wall<=6000&&Date.now()>=packet.wall){
        prefixReceipt={id,text:"条件校时继续读取",rawRefusal:output.reason};
      }
    }
  }catch{prefixReceipt={id,text:"初始消息证据不完整或超时"};}
  finally {if(installed)pythonRuntime.globals.delete("_prefix_native_text");}
};
window.livePrefixReceipt=id=>liveEvidence?.id===id&&prefixReceipt?.id===id?prefixReceipt.text:null;
window.pushLiveEvidenceChunk=(id,index,total,chunk)=>{
  if(liveEvidence?.id!==id)return;
  if(!chunkInto(liveEvidence,id,index,total,chunk)){
    liveEvidence=undefined;stopRisk();reportCapture(id,"实时采集证据缺失或越界，已阻断。");
  }
};
window.failLiveEvidence=(id,reason)=>{
  if(liveEvidence?.id!==id)return;
  liveEvidence=undefined;prefixEvidence=undefined;prefixReceipt=undefined;referenceRun=undefined;
  previousCancel();stopRisk();
  reportCapture(id,"实时准入未通过： "+String(reason).slice(0,120)+"。不会生成策略单。");
};
window.finishLiveEvidence=id=>{
  const state=liveEvidence;
  if(state?.id!==id)return;
  liveEvidence=undefined;prefixEvidence=undefined;prefixReceipt=undefined;
  if(!pythonRuntime||activeFeed?.id!==id||state.total!==state.chunks.length){
    reportCapture(id,"实时证据不完整或本地引擎未就绪，已阻断。");return;
  }
  try {
    const packet=readChunks(state);
    // Frozen capture is an observation, not a claim a socket is still running.
    if(!Number.isSafeInteger(packet.wall)||packet.wall>Date.now()||Date.now()-packet.wall>15000)
      throw Error("stale capture");
    pythonRuntime.globals.set("_live_native_text",JSON.stringify({packet,periods:activeFeed.periods}));
    const output=JSON.parse(pythonRuntime.runPython(
      "import json\nfrom live_replay import check_live_recording\n_x=json.loads(_live_native_text)\njson.dumps(check_live_recording(_x['packet'],_x['periods']),ensure_ascii=False,allow_nan=False)"
    ));
    if(output.publish!==false||typeof output.ready!=="boolean")throw Error("invalid output");
    if(state.hold){
      if(output.ready&&handshake?.id===id){
        handshake.worker.postMessage({id,mode:"prepare",packet,periods:activeFeed.periods,profile:state.profile});
        livePanel.textContent="首次准入通过；待同连接二次核验，不发布策略。";return;
      }
      if(handshake?.id===id)handshake.phase="failed";
    }else if(output.ready&&state.profile)evaluateShadow(id,packet,activeFeed.periods,state.profile);
    else if(state.profile)riskPanel.textContent="行情未通过；不运行影子策略核验。";
    reportCapture(id,(output.ready?"采集时准入通过：":"实时准入未通过：")+output.reason+
      (output.ready?"\n九频道 "+output.subscriptions+"/9 · 八周期 "+output.periods+"/8 · 消息 "+output.frames:"")+
      "\n仅为本次采集证据；真实策略发布未开放。");
  } catch {
    reportCapture(id,"采集证据超时或校验失败，已阻断。");
    if(handshake?.id===id)handshake.phase="failed";
  } finally {
    pythonRuntime.globals.delete("_live_native_text");
  }
};

// Independent historical conditional reference; never a live gate or strategy
// worker entry. Only native explicitly opted-in run can submit one after
// original raw capture receipt. Native owner closes socket before post samples.
function clockReferenceReplay(packet,periods,proof,full){
  let installed=false;
  try{
    pythonRuntime.globals.set("_clock_reference_native",JSON.stringify({packet,periods,proof,full}));installed=true;
    return JSON.parse(pythonRuntime.runPython(
      "import json\nfrom reference_clock import assess, assess_closed_only\n_x=json.loads(_clock_reference_native)\n_ref=assess(_x['packet'],_x['periods'],_x['proof'],full=_x['full'])\nif _x['full'] and not _ref['conditional_historical']: _ref['closed_observation']=assess_closed_only(_x['packet'],_x['periods'],_x['proof'])\njson.dumps(_ref,ensure_ascii=False,allow_nan=False)"
    ));
  }catch{return null}
  finally{if(installed)pythonRuntime.globals.delete("_clock_reference_native")}
}
window.beginClockReference=(id,referenceText)=>{
  if(referenceRun?.id!==id||referenceRun.used||activeFeed?.id!==id||liveReceipt?.id!==id||
      typeof referenceText!=="string"||referenceText.length>8192)return;
  referenceRun.used=true;
  try{referenceRun.evidence={id,chunks:[],size:0,total:null,proof:JSON.parse(referenceText)}}catch{}
};
window.pushClockReferenceChunk=(id,index,total,chunk)=>{
  if(referenceRun?.id!==id||!referenceRun.evidence)return;
  if(!chunkInto(referenceRun.evidence,id,index,total,chunk))referenceRun.evidence=undefined;
};
window.finishClockReference=id=>{
  if(referenceRun?.id!==id||activeFeed?.id!==id||liveReceipt?.id!==id)return;
  const state=referenceRun.evidence;
  referenceRun=undefined;
  if(!state||!pythonRuntime)return;
  const original=liveReceipt.text;
  try{
    const packet=readChunks(state);
    // Original raw 15-second replay remains unmodified; post clock evidence
    // is historical only and arrives within its independently bounded 30s
    // group plus 2s UI delivery allowance.
    if(!Number.isSafeInteger(packet.wall)||packet.wall>Date.now()||Date.now()-packet.wall>32000)throw Error("expired historical reference");
    const output=clockReferenceReplay(packet,activeFeed.periods,state.proof,true);
    const offsets=output?.offset_interval;
    if(output?.conditional_historical===true&&output?.collection_allowed===false&&output?.ready===false&&output?.publish===false&&
       Array.isArray(offsets)&&offsets.length===2&&offsets.every(Number.isSafeInteger)&&offsets[0]>=-5000&&offsets[1]<=5000&&offsets[0]<=offsets[1]&&offsets[1]-offsets[0]<=300&&Date.now()-packet.wall<=32000&&Date.now()>=packet.wall){
      reportCapture(id,original+"\n条件校时后历史采集核验通过：9/9频道 · 8/8周期 · 19/19公开读取 · 时间条件区间 ["+offsets[0]+", "+offsets[1]+"]ms。非当前实时策略，不发布。");
    }else {
      const history=output?.closed_observation, offsets=history?.offset_interval, asOf=history?.as_of_interval;
      const keys=["1m","5m","15m","30m","1h","4h","1d","1w"];
      const interval=x=>Array.isArray(x)&&x.length===2&&x.every(Number.isSafeInteger)&&x[0]<=x[1]&&x[1]-x[0]<=300;
      const valid=history?.closed_only===true&&history.ready===false&&history.publish===false&&
        interval(offsets)&&offsets[0]>=-5000&&offsets[1]<=5000&&interval(asOf)&&
        [packet.startWall,packet.elapsed,packet.startElapsed].every(Number.isSafeInteger)&&
        asOf[0]===packet.startWall+packet.elapsed-packet.startElapsed+offsets[0]&&
        asOf[1]===packet.startWall+packet.elapsed-packet.startElapsed+offsets[1]&&
        Number.isSafeInteger(history.ws_rows_excluded)&&Number.isSafeInteger(history.ws_uncertain)&&
        history.ws_uncertain>0&&history.ws_uncertain<=history.ws_rows_excluded&&
        history.periods&&Object.keys(history.periods).length===8&&keys.every(k=>{
          const r=history.periods[k];
          return r?.ready===true&&Number.isSafeInteger(r.size)&&r.size>=200&&r.size<=500&&
            Number.isSafeInteger(r.close_time)&&r.close_time<=asOf[0]&&[-1,0,1].includes(r.trend)&&
            (r.rsi===null||(Number.isFinite(r.rsi)&&r.rsi>=0&&r.rsi<=100));
        })&&Date.now()-packet.wall<=32000&&Date.now()>=packet.wall;
      if(valid){
        // Archive only: no quote, live freshness badge, strategy candidate,
        // worker, or reuse by the ordinary closed-feed/live path.
        const stamp=new Date(asOf[0]).toLocaleString("zh-CN");
        const lines=keys.map(k=>{const r=history.periods[k];return k+"："+(r.trend===1?"偏多":r.trend===-1?"偏空":"中性")+" · "+r.size+" 根已收盘K线";});
        closed.textContent="独立收盘历史分析（本次冻结快照，非实时） · "+stamp+"\n"+lines.join("\n")+"\n所有WebSocket行情值均未使用；19/19公开读取，八周期独立双读通过。";
        strategy.textContent="观望：实时行情时间仍不确定，不评估策略或生成策略单。";
        reportCapture(id,original+"\n完整实时条件核验仍未通过；独立收盘历史分析8/8周期通过。隔离全部"+history.ws_rows_excluded+"条WS行情值（"+history.ws_uncertain+"条时间不确定），不发布策略。");
      }else reportCapture(id,original+"\n条件校时历史核验未通过，原准入结果不变；不发布。");
    }
  }catch{reportCapture(id,original+"\n条件校时证据过期或不完整，原准入结果不变；不发布。")}
};

// Foreground continuous native-to-worker bridge. A serialized exact receipt
// is consumed once by the native owner. Only positive finalization can
// carry the bounded private rollback payload, never rendered or published.
const rollingStages={rolling_start:"rolling-started",rolling_step:"rolling-batch",
  rolling_prepare:"rolling-prepared",rolling_finalize:"rolling-finalized"};
const rollingAnalysisReasons=new Set(["关键周期冲突","行情或结构变化","无合格候选或风控拒绝","独立风控验证未通过","候选通过独立校验，尚未发布",
  ...["1m","5m","15m","30m","1h","4h","1d","1w"].map(k=>k+" 极端波动")]);
const analysisPeriods=["1m","5m","15m","30m","1h","4h","1d","1w"];
const analysisFamilies=["趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"];
function boundedRollingAnalysis(v){
  return v&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===5&&
    Number.isSafeInteger(v.at)&&Number.isSafeInteger(v.as_of)&&v.at-v.as_of>=0&&v.at-v.as_of<=8000&&
    rollingAnalysisReasons.has(v.reason)&&Array.isArray(v.periods)&&v.periods.length===8&&v.periods.every(d=>[-1,0,1].includes(d))&&
    Array.isArray(v.families)&&v.families.length===6&&v.families.every(d=>[0,1,2].includes(d));
}
function resetRollingAnalysis(r){
  if(r?.analysisTimer)clearTimeout(r.analysisTimer);
  if(r){r.analysis=null;r.analysisTimer=null;}
  strategy.textContent="未开放真实策略单。";
}
function renderRollingAnalysis(r){
  const v=r.analysis;
  if(!v||Date.now()<v.at||Math.floor(Date.now()/60000)!==Math.floor(v.at/60000)){resetRollingAnalysis(r);return;}
  const time=new Date(v.at).toLocaleTimeString("zh-CN",{hour12:false});
  const trends=v.periods.map((d,i)=>analysisPeriods[i]+" "+({"-1":"下行","0":"中性","1":"上行"}[d]));
  const families=v.families.map((d,i)=>analysisFamilies[i]+"："+["风险门阻断","结构条件存在（不代表可执行）","结构条件不足"][d]);
  strategy.textContent="本分钟独立实时分析快照（"+time+"；非可执行策略）\n"+
    "决策："+v.reason+"\n"+trends.join(" · ")+"\n"+families.join(" · ");
}
window.clearRollingAnalysis=id=>{if(rollingRun?.id===id)resetRollingAnalysis(rollingRun);};
window.rollingAnalysis=(id,v)=>{
  const r=rollingRun;
  if(r?.id!==id||r.failed)return;
  if(!boundedRollingAnalysis(v)||Date.now()<v.at||Date.now()-v.at>2000||
     Math.floor(Date.now()/60000)!==Math.floor(v.at/60000)){resetRollingAnalysis(r);return;}
  resetRollingAnalysis(r);r.analysis=v;
  renderRollingAnalysis(r);
  r.analysisTimer=setTimeout(()=>{if(rollingRun===r)resetRollingAnalysis(r);},60000-Date.now()%60000);
};
const rollingStepDiagnostic=/^(?:READY|MARKET_(?:QUOTE_AMBIGUITY|COHERENCE|STALE|GAP|RECOVERING|QUOTE_HISTORY|LIMITED|OTHER|HEARTBEAT_STALE|QUOTE_FUTURE|QUOTE_OLD)|RISK_(?:SESSION|STALE|ROLLOVER|MARKET|PROFILE|OTHER))$/;
const rollingNeeds=new Set(["period:1m","period:5m","period:15m","period:30m","period:1h","period:4h","period:1d","period:1w",
  "risk:contracts","risk:premiumIndex","risk:fundingRate"]);
function stopRollingPane(){
  if(rollingRun?.worker)rollingRun.worker.terminate();
  if(rollingRun)resetRollingAnalysis(rollingRun);
  rollingRun=undefined;
}
const rollingGateDetail=/^(?:PACKET|FRAME|PERIODS|ACK|PAIR_(?:1m|5m|15m|30m|1h|4h|1d|1w)_(?:SHAPE|CLOCK|COUNT|ROWS|MISMATCH|BOUNDARY|NUMBER|GAP|OTHER|ACK|ROLLOVER)|RISK_(?:MISSING|CONTRACTS|PREMIUM|FUNDING)|MARKET_(?:COHERENCE|STALE|GAP|RECOVERING|QUOTE_HISTORY|LIMITED|QUOTE_AMBIGUITY|QUOTE_FUTURE|QUOTE_OLD|HEARTBEAT_STALE|OTHER)|INSPECTION(?:_(?:VOLUME|PROFILE|CONTRACTS|PREMIUM|FUNDING|VIEW))?|UNKNOWN)$/;
const rollingFailureCodes=new Set(["INITIAL_REST_PACING","INITIAL_REST_CLOCK","INITIAL_STRICT_GATE","INITIAL_CLOCK","INITIAL_MODE","INITIAL_PROTOCOL"]);
function failRollingPane(r,reason="PANE_PROTOCOL",diagnostic){
  if(rollingRun!==r)return;
  r.failed=true;r.failure=reason;r.failureDiagnostic=diagnostic;r.pending=null;r.receipt=null;resetRollingAnalysis(r);
  if(r.worker){r.worker.terminate();r.worker=null;}
  livePanel.textContent="持续会话核验已停止；行情和风险结果不可用。";
  riskPanel.textContent="本次持续核验未完成，不发布策略。";
  strategy.textContent="观望：实时核验失效。";
}
function startRollingPane(id,profile){
  stopRollingPane();stopRisk();
  const r={id,profile,next:1,pending:null,receipt:null,failed:false,worker:null};
  rollingRun=r;
  if(!profile){failRollingPane(r);return;}
  try{
    const w=new Worker("risk-worker.js",{type:"module"});
    r.worker=w;
    w.onmessage=e=>{
      if(rollingRun!==r||r.failed||r.worker!==w)return;
      const v=e.data,p=r.pending;
      if(p?.sent&&p.mode==="rolling_start"&&v?.id===id&&v.serial===p.serial&&
         v.stage==="failed"&&v.publish===false&&rollingFailureCodes.has(v.reason)){
        const diagnostic=v.reason==="INITIAL_STRICT_GATE"?(typeof v.diagnostic==="string"&&v.diagnostic.trim()===v.diagnostic&&rollingGateDetail.test(v.diagnostic)?v.diagnostic:"UNKNOWN"):undefined;
        failRollingPane(r,v.reason,diagnostic);return;
      }
      if(!p||!p.sent||v?.id!==id||v.serial!==p.serial||v.stage!==rollingStages[p.mode]||
          v.publish!==false||typeof v.ready!=="boolean"){failRollingPane(r);return;}
      const safe={id,serial:p.serial,stage:v.stage,ready:v.ready,publish:false};
      if(p.mode==="rolling_start"||p.mode==="rolling_step"){
        if(v.accepted!==true||!Number.isSafeInteger(v.next_frame)||v.next_frame<0||
           (p.mode==="rolling_start"&&v.ready!==false)){failRollingPane(r);return;}
        safe.accepted=true;safe.next_frame=v.next_frame;
        if(p.mode==="rolling_start"&&p.recovery){
          const proof=v.volume_recovery;
          if(!proof||Object.keys(proof).length!==2||!Array.isArray(proof.confirmed)||!Array.isArray(proof.outside)){failRollingPane(r);return;}
          const values=[...proof.confirmed,...proof.outside];
          if(values.length!==p.recovery.length||new Set(values).size!==values.length||
             !values.every(n=>typeof n==="string"&&p.recovery.includes(n))){failRollingPane(r);return;}
          safe.volume_recovery={confirmed:proof.confirmed.slice(),outside:proof.outside.slice()};
        }else if(Object.hasOwn(v,"volume_recovery")){failRollingPane(r);return;}
        if(p.mode==="rolling_step"){
          if(!Array.isArray(v.needs)||v.needs.length>11||new Set(v.needs).size!==v.needs.length||
             !v.needs.every(x=>rollingNeeds.has(x))){failRollingPane(r);return;}
          safe.needs=v.needs.slice();
          if(Object.hasOwn(v,"diagnostic")||Object.hasOwn(v,"observed_wall")){
            if(typeof v.diagnostic!=="string"||!rollingStepDiagnostic.test(v.diagnostic)||
               (v.diagnostic==="READY")!==v.ready||!Number.isSafeInteger(v.observed_wall)){failRollingPane(r);return;}
            safe.diagnostic=v.diagnostic;safe.observed_wall=v.observed_wall;
          }
        }
      }else if(v.ready!==false){failRollingPane(r);return;}
      else if(p.mode==="rolling_prepare"&&typeof v.prepared==="boolean")safe.prepared=v.prepared;
      else if(p.mode==="rolling_finalize"&&typeof v.independent_candidate==="boolean"&&
          typeof v.decision_completed==="boolean"&&(!v.independent_candidate||v.decision_completed)){
        safe.decision_completed=v.decision_completed;
        safe.independent_candidate=v.independent_candidate;
        if(Object.hasOwn(v,"analysis")){
          if(!v.decision_completed||!boundedRollingAnalysis(v.analysis)){failRollingPane(r);return;}
          safe.analysis=v.analysis;
        }
        if(v.independent_candidate){
          const x=v.rehearsal, object=o=>o&&typeof o==="object"&&!Array.isArray(o);
          if(!object(x)||Object.keys(x).length!==4||!object(x.ticket)||!object(x.limits)||!object(x.quote)||
             !Number.isSafeInteger(x.at)||JSON.stringify(x).length>120000){failRollingPane(r);return;}
          safe.rehearsal={ticket:x.ticket,limits:x.limits,quote:x.quote,at:x.at};
        }
      }
      else{failRollingPane(r);return;}
      r.pending=null;r.receipt=safe;
    };
    w.onerror=()=>failRollingPane(r);
    w.postMessage({id,mode:"warm"});
    riskPanel.textContent="持续会话本地引擎预热中；不发布策略。";
  }catch{failRollingPane(r);}
}
function reserveRolling(id,serial,mode){
  const r=rollingRun;
  if(!r||r.id!==id||r.failed)return null;
  if(r.pending||r.receipt||!Number.isSafeInteger(serial)||serial!==r.next||
      !Object.hasOwn(rollingStages,mode)||
      (serial===1)!==(mode==="rolling_start")){failRollingPane(r);return null;}
  r.next++;
  r.pending={id,serial,mode,chunks:[],total:null,size:0,sent:false};
  return r;
}
window.beginRollingInput=(id,serial,mode)=>{
  if(mode!=="rolling_start"&&mode!=="rolling_step"){
    if(rollingRun?.id===id)failRollingPane(rollingRun);return;
  }
  reserveRolling(id,serial,mode);
};
window.pushRollingInput=(id,serial,index,total,chunk)=>{
  const r=rollingRun;
  if(r?.id===id&&!r.failed&&(!r.pending||r.pending.serial!==serial||r.pending.sent||
      !chunkInto(r.pending,id,index,total,chunk)))failRollingPane(r);
};
window.finishRollingInput=(id,serial)=>{
  const r=rollingRun,p=r?.pending;
  if(r?.id!==id||r.failed)return;
  try{
    if(!p||p.serial!==serial||p.sent||!r.worker)throw Error();
    const packet=readChunks(p);
    const initial=p.mode==="rolling_start",now=Date.now();
    if(!Number.isSafeInteger(packet.wall)||packet.wall>now||now-packet.wall>(initial?15000:2000))throw Error();
    if(initial&&activeFeed?.id!==id)throw Error();
    if(Object.hasOwn(packet,"volumeRecovery")){
      if(!initial||!Array.isArray(packet.volumeRecovery)||packet.volumeRecovery.length<1||packet.volumeRecovery.length>16||
         !packet.volumeRecovery.every(x=>x&&Object.keys(x).length===3&&["1m","5m","15m","30m","1h","4h","1d","1w"].includes(x.period)&&Number.isSafeInteger(x.open)&&Number.isSafeInteger(x.priorReceipt)))throw Error();
      p.recovery=packet.volumeRecovery.map(x=>x.period+":"+x.open);
      if(new Set(p.recovery).size!==p.recovery.length)throw Error();
    }
    p.chunks=[];p.sent=true;
    r.worker.postMessage({id,serial,mode:p.mode,packet,
      ...(initial?{periods:activeFeed.periods,profile:r.profile}:{})});
    if(initial){activeFeed=undefined;liveEvidence=undefined;prefixEvidence=undefined;prefixReceipt=undefined;}
  }catch{failRollingPane(r);}
};
window.rollingAction=(id,serial,mode)=>{
  if(mode!=="rolling_prepare"&&mode!=="rolling_finalize"){
    if(rollingRun?.id===id)failRollingPane(rollingRun);return;
  }
  const r=reserveRolling(id,serial,mode);
  if(!r)return;
  try{r.pending.sent=true;r.worker.postMessage({id,serial,mode});}
  catch{failRollingPane(r);}
};
window.takeRollingReceipt=(id,serial)=>{
  const r=rollingRun;
  if(r?.id!==id||r.failed)return JSON.stringify({failed:true,reason:r?.id===id?r.failure:"PANE_PROTOCOL",...(r?.id===id&&r.failureDiagnostic?{diagnostic:r.failureDiagnostic}:{})});
  if(r.receipt?.serial!==serial)return null;
  const v=r.receipt;r.receipt=null;return JSON.stringify(v);
};
// These are non-executable labels from the trusted native owner only.
// The current decision watermark is checked natively for every operation.
window.rollingDisplay=(id,state)=>{
  const r=rollingRun;
  if(r?.id!==id||r.failed)return;
  const labels={
    waiting:"持续连接中，等待当前八周期及风险证据。",
    admitted:"最近一次当前行情核验通过，持续采集；未发布策略。",
    checking:"正在核对新行情或收盘双读，旧策略结果不可用。",
    incomplete:"本次两阶段分析证据不足或未完成；不能视为观望结论，不发布。",
    observed:"最近一次同会话独立决策已完成；观望、无合格候选或风控拒绝，不发布。",
    candidate:"本次候选通过独立校验与本地事务回滚演练；未开放策略发布。"
  };
  if(!Object.hasOwn(labels,state)){failRollingPane(r);return;}
  livePanel.textContent=labels[state];
  closed.textContent="持续模式：已收盘证据由独立 Worker 核对，历史冻结结果不作为实时依据。";
  riskPanel.textContent="明确选择的参考方案，仅持续内部核验。";
  if(state==="checking"||state==="incomplete"||state==="waiting")resetRollingAnalysis(r);
  else renderRollingAnalysis(r);
};
window.endRollingRun=(id)=>{
  if(rollingRun?.id!==id)return;
  stopRollingPane();previousCancel();
  livePanel.textContent="持续会话已结束，所有实时核验结果失效。";
  riskPanel.textContent="未发布策略。";
};
