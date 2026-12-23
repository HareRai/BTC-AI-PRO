"use strict";
// This script is bundled only into the integrated private app-assets page.
// It consumes native-supplied, bounded captured evidence; cannot fetch network.
const livePanel=document.querySelector("#live-diagnostic");
let liveEvidence;
const previousBegin=window.beginClosedFeed;
window.beginClosedFeed=id=>{previousBegin(id);liveEvidence=undefined;livePanel.textContent="未进行实时准入核验。";};
const previousCancel=window.cancelClosedFeed;
window.cancelClosedFeed=()=>{
  previousCancel();
  liveEvidence=undefined;
  livePanel.textContent="未进行实时准入核验。";
};
window.beginLiveEvidence=id=>{
  liveEvidence={id,chunks:[],size:0,total:null};
  livePanel.textContent="正在核验同一会话的逐笔成交、八周期订阅及收盘数据。";
};
window.pushLiveEvidenceChunk=(id,index,total,chunk)=>{
  const state=liveEvidence;
  if(!state||state.id!==id) return;
  if(!Number.isInteger(total)||total<1||total>512||index!==state.chunks.length||
    (state.total!==null&&state.total!==total)||typeof chunk!=="string"||
    chunk.length>32768||state.size+chunk.length>16*1024*1024||
    !/^[A-Za-z0-9+/=]+$/.test(chunk)){
    liveEvidence=undefined;livePanel.textContent="实时采集证据缺失或越界，已阻断。";return;
  }
  state.total=total;state.chunks.push(chunk);state.size+=chunk.length;
};
window.failLiveEvidence=(id,reason)=>{
  if(liveEvidence?.id!==id)return;
  liveEvidence=undefined;
  previousCancel();
  livePanel.textContent="实时准入未通过： "+String(reason).slice(0,120)+"。不会生成策略单。";
};
window.finishLiveEvidence=id=>{
  const state=liveEvidence;
  if(state?.id!==id)return;
  liveEvidence=undefined;
  if(!pythonRuntime||activeFeed?.id!==id||state.total!==state.chunks.length){
    livePanel.textContent="实时证据不完整或本地引擎未就绪，已阻断。";return;
  }
  try {
    const bytes=Uint8Array.from(atob(state.chunks.join("")),x=>x.charCodeAt(0));
    const packet=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
    // Frozen capture is an observation, not a claim a socket is still running.
    if(!Number.isSafeInteger(packet.wall)||packet.wall>Date.now()||Date.now()-packet.wall>15000)
      throw Error("stale capture");
    pythonRuntime.globals.set("_live_native_text",JSON.stringify({packet,periods:activeFeed.periods}));
    const output=JSON.parse(pythonRuntime.runPython(
      "import json\nfrom live_replay import check_live_recording\n_x=json.loads(_live_native_text)\njson.dumps(check_live_recording(_x['packet'],_x['periods']),ensure_ascii=False,allow_nan=False)"
    ));
    if(output.publish!==false||typeof output.ready!=="boolean")throw Error("invalid output");
    livePanel.textContent=(output.ready?"采集时准入通过：":"实时准入未通过：")+output.reason+
      (output.ready?"\n九频道 "+output.subscriptions+"/9 · 八周期 "+output.periods+"/8 · 消息 "+output.frames:"")+
      "\n仅为本次采集证据；真实策略发布未开放。";
  } catch {
    livePanel.textContent="采集证据超时或校验失败，已阻断。";
  } finally {
    pythonRuntime.globals.delete("_live_native_text");
  }
};
