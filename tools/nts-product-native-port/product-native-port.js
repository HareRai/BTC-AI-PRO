"use strict";
// One transport, scoped to the exact packaged local-only page. No DOM output,
// global functions, console logs, external networking, or private payload mode.
(()=>{
  let connected=false, dead=false, port=null, worker=null, pending=null, serial=0;
  const allowed=new Set(["warm","configure_explicit","probe","calibrate","initial","step","prepare","finalize","callback","take_frozen","revoke"]);
  const close=()=>{dead=true;pending=null;if(worker)worker.terminate();worker=null;if(port)port.close();port=null;};
  const refuse=id=>{if(port&&!dead)port.postMessage(JSON.stringify({id,result:{ready:false,publish:false,refused:true,reason:"private worker channel refused"}}));close();};
  const receiver=e=>{
    if(dead||!port)return;
    let x;
    try{
      x=JSON.parse(e.data);
      if(!x||!Number.isSafeInteger(x.id)||x.id!==serial+1||pending!==null||!allowed.has(x.mode)||typeof x.raw!=="string"||x.raw.length>12*1024*1024)throw Error();
      if(x.mode==="warm"){
        if(worker)throw Error();
        worker=new Worker("risk-worker.js",{type:"module"});
        worker.onmessage=event=>{
          const z=event.data;
          try{
            if(dead||!z||pending===null||z.id!==pending||z.result?.ready!==false||z.result?.publish!==false)throw Error();
            const wire=JSON.stringify({id:z.id,result:z.result});
            if(wire.length>8192)throw Error();
            pending=null;port.postMessage(wire);
            if(z.result.refused===true)close();
          }catch{refuse(pending??serial);}
        };
        worker.onerror=()=>refuse(pending??serial);
      }
      if(!worker)throw Error();
      pending=x.id;serial=x.id;worker.postMessage(x); // raw remains original string
    }catch{refuse(Number.isSafeInteger(x?.id)?x.id:serial);}
  };
  const bootstrap=e=>{
    if(connected||dead||e.data!=="BTC_NATIVE_ONLY_V1"||e.ports?.length!==1)return;
    connected=true;window.removeEventListener("message",bootstrap);
    port=e.ports[0];port.onmessage=receiver;port.start();
    port.postMessage(JSON.stringify({channel:"ready"}));
  };
  window.addEventListener("message",bootstrap);
})();
