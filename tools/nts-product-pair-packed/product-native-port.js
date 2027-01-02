"use strict";
// One transport, scoped to the exact packaged local-only page. No DOM output,
// global functions, console logs, external networking, or DOM-visible payload mode. Prospective guarded private pair.
(()=>{
  let connected=false, dead=false, port=null, worker=null, pending=null, serial=0;
  const allowed=new Set(["warm","configure_explicit","probe","calibrate","initial","step","prepare","finalize","callback","take_frozen","revoke","take_native_pair"]);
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
            if(dead||!z||pending===null||z.id!==pending.id||z.result?.ready!==false||z.result?.publish!==false)throw Error();
            const pairMode=pending.mode==="take_native_pair";
            const r=z.result;
            if(pairMode&&r.refused!==true){
              if(Object.keys(r).length!==4||r.private_only!==true||typeof r.pair_raw!=="string"||r.pair_raw.length<1||r.pair_raw.length>240000)throw Error();
            }else if(Object.hasOwn(r,"pair_raw")||Object.hasOwn(r,"private_only"))throw Error();
            const wire=JSON.stringify({id:z.id,result:r});
            if(wire.length>(pairMode?512*1024:8192))throw Error();
            pending=null;port.postMessage(wire);
            if(z.result.refused===true)close();
          }catch{refuse(pending?.id??serial);}
        };
        worker.onerror=()=>refuse(pending?.id??serial);
      }
      if(!worker)throw Error();
      pending={id:x.id,mode:x.mode};serial=x.id;worker.postMessage(x); // raw remains original string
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
