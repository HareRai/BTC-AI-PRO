(()=>{"use strict";
 // Explicit offline instrumentation only. Not installed in normal UI or
 // exposed over a native JS bridge; product worker talks to trusted test page.
 let worker=null,active=null,id=0,receipt=null;
 const close=()=>{if(worker){worker.onmessage=null;worker.onerror=null;worker.terminate();worker=null;}active=null;receipt=null;};
 window.productBootNew=()=>{
   close();id=0;worker=new Worker("risk-worker.js",{type:"module"});
   worker.onmessage=e=>{if(!active||active!==e.data?.id||!e.data.result){close();return;}receipt=e.data;active=null;};
   worker.onerror=()=>{if(active){receipt={id:active,result:{ready:false,publish:false,refused:true,reason:"worker load/runtime error"}};active=null;}};
   return true;
 };
 window.productBootCall=(n,mode,raw,revision,owner_generation)=>{
   if(!worker||active||n!==id+1||typeof raw!=="string"||raw.length>4096)return false;
   id=n;active=n;receipt=null;worker.postMessage({id:n,mode,raw,revision,owner_generation});return true;
 };
 window.productBootReceipt=n=>receipt?.id===n?receipt.result:null;
 window.productBootClose=()=>{close();return true;};
})();
