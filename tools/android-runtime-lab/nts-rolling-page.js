(()=>{"use strict";
  // Explicit isolated instrumentation controls this worker. No DOM strategy,
  // no account/profile and no ordinary worker protocol is installed.
  const worker=new Worker("risk-worker.js",{type:"module"});let id=0,active=null,result=null,failed=false;
  worker.onmessage=e=>{
    if(failed||!active||e.data?.id!==active.id||!e.data.result){failed=true;worker.terminate();return;}
    result=e.data;active=null;
  };
  worker.onerror=()=>{failed=true;worker.terminate();};
  window.ntsRollingBegin=(n,mode)=>{
    if(failed||active||n!==id+1)return false;
    id=n;result=null;active={id:n,mode,parts:[],size:0};return true;
  };
  window.ntsRollingPush=(n,index,count,chunk)=>{
    if(!active||active.id!==n||active.parts.length!==index||count<1||count>512||typeof chunk!=="string"||chunk.length>32768||index>=count)return false;
    active.parts.push(chunk);active.size+=chunk.length;return active.size<=16*1024*1024;
  };
  window.ntsRollingDispatch=(n,count,before,wall_before)=>{
    if(!active||active.id!==n||active.parts.length!==count||!Number.isSafeInteger(before)||!Number.isSafeInteger(wall_before))return false;
    let raw;
    try{const bytes=Uint8Array.from(atob(active.parts.join("")),c=>c.charCodeAt(0));raw=new TextDecoder("utf-8",{fatal:true}).decode(bytes);}
    catch(_){failed=true;worker.terminate();return false;}
    worker.postMessage({id:n,mode:active.mode,raw,before,wall_before});return true;
  };
  window.ntsRollingReceipt=n=>result?.id===n?result.result:null;
  window.ntsRollingStop=()=>{failed=true;worker.terminate();return true;};
})();
