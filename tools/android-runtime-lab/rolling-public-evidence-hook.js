// Disposable Android instrumentation only. Not bundled in the user APK.
// Forward the actual Worker message unchanged FIRST. Capture references
// to the exact immutable public initial inputs; never profile, ticket,
// risk settings, user data or a later reconstructed recording.
(()=>{
  "use strict";
  const original=Worker.prototype.postMessage;
  let latest=null,text=null;
  const exact=(o,keys)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).sort().join(",")===keys;
  Worker.prototype.postMessage=function(message,...extra){
    const result=Reflect.apply(original,this,[message,...extra]);
    try{
      if(message?.mode==="rolling_start"&&message.serial===1&&
         Number.isSafeInteger(message.id)&&
         exact(message.packet,"admissionMode,elapsed,frames,riskInputs,session,startElapsed,startWall,wall")&&
         message.packet.admissionMode==="closed-dual-v1"&&
         exact(message.packet.riskInputs,"contracts,fundingRate,premiumIndex")&&
         exact(message.periods,"15m,1d,1h,1m,1w,30m,4h,5m")&&
         Array.isArray(message.packet.frames)&&message.packet.frames.length<=4096){
        latest={packet:message.packet,periods:message.periods};text=null;
      }
    }catch{} // test capture can neither deny nor authorize the real request
    return result;
  };
  window.rollingLabEvidenceSize=()=>{
    if(!latest)return 0;
    text=JSON.stringify(latest);
    if(text.length>16*1024*1024){text=null;return -1;}
    return text.length;
  };
  window.rollingLabEvidenceChunk=(start,end)=>typeof text==="string"&&Number.isSafeInteger(start)&&
    Number.isSafeInteger(end)&&start>=0&&start<=end&&end-start<=32768&&end<=text.length?text.slice(start,end):null;
  window.rollingLabEvidenceClear=()=>{latest=text=null;Worker.prototype.postMessage=original;return true;};
  return true;
})()
