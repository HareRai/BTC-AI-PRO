/* Explicit isolated native-clock observation only. No risk worker, strategy,
   market readiness, publication, synthetic market data or external request. */
(() => {
  "use strict";
  let run=null, pending=null, receipt=null;
  const failure=(id,phase)=>({id,phase,ready:false,publish:false,utc_authority_established:false,prefix_ok:false,conditional_both_endpoints_accept:false});
  function active(id){return run===id && Number.isSafeInteger(id) && id>0;}
  window.beginNtsObservation=id=>{
    if(!Number.isSafeInteger(id)||id<=0||run!==null)return false;
    run=id;pending=null;receipt=null;return true;
  };
  window.cancelNtsObservation=id=>{
    if(run!==id)return;
    run=null;pending=null;receipt=null;
  };
  window.startNtsObservation=(id,phase)=>{
    if(!active(id)||pending!==null||!["prefix","full"].includes(phase))return;
    if(phase==="full"&&!(receipt?.id===id&&receipt?.phase==="prefix"&&receipt?.prefix_ok===true))return;
    receipt=null;pending={id,phase,total:null,chunks:[],size:0};
  };
  window.pushNtsObservation=(id,index,total,chunk)=>{
    if(!active(id)||!pending||pending.id!==id)return;
    if(!chunkInto(pending,id,index,total,chunk)){
      receipt=failure(id,pending.phase);pending=null;
    }
  };
  window.finishNtsObservation=id=>{
    if(!active(id)||!pending||pending.id!==id)return;
    const state=pending;pending=null;let installed=false;
    let result=failure(id,state.phase);
    try{
      if(!pythonRuntime||state.total!==state.chunks.length)throw Error("incomplete");
      const bytes=Uint8Array.from(atob(state.chunks.join("")),x=>x.charCodeAt(0));
      const exact=new TextDecoder("utf-8",{fatal:true}).decode(bytes);
      const raw=JSON.parse(exact);
      const full=state.phase==="full",limit=full?15000:6000;
      if(raw.scope!=="nonpublishing-native-nts-market-v1"||raw.phase!==state.phase||raw.proof?.kind!=="native-nts-capture-research-v2"||
          !Number.isSafeInteger(raw.packet?.session)||raw.packet.session<=0||
          !Number.isSafeInteger(raw.packet.wall)||raw.packet.wall>Date.now()||Date.now()-raw.packet.wall>limit)throw Error("scope or deadline");
      pythonRuntime.globals.set("_nts_native_exact",exact);installed=true;
      const r=JSON.parse(pythonRuntime.runPython(
        "import hashlib,json\nfrom native_capture_replay import native_replay\n_e=json.loads(_nts_native_exact)\n_r=native_replay(_e['packet'],_e['periods'],_e['proof'],full=_e['phase']=='full')\n_r.update(sha256=hashlib.sha256(_nts_native_exact.encode('utf-8')).hexdigest(),phase=_e['phase'],session=_e['packet']['session'])\njson.dumps(_r,ensure_ascii=False,allow_nan=False)"
      ));
      if(!active(id)||raw.packet.wall>Date.now()||Date.now()-raw.packet.wall>limit||
         r.ready!==false||r.publish!==false||r.utc_authority_established!==false||
         r.session!==raw.packet.session||r.phase!==state.phase||!(/^[0-9a-f]{64}$/.test(r.sha256)))throw Error("receipt scope or deadline");
      result={id,phase:r.phase,session:r.session,sha256:r.sha256,ready:false,publish:false,utc_authority_established:false,
        prefix_ok:r.prefix_ok===true,conditional_both_endpoints_accept:r.conditional_both_endpoints_accept===true,
        reason:typeof r.reason==="string"?r.reason.slice(0,180):""};
    }catch{}
    finally{if(installed)for(const name of ["_nts_native_exact","_e","_r"])try{pythonRuntime.globals.delete(name);}catch{}}
    if(active(id))receipt=result;
  };
  window.ntsObservationReceipt=(id,phase)=>active(id)&&receipt?.phase===phase?JSON.stringify(receipt):null;
  // No UI rendering. A general pane cancellation revokes all lab evidence.
  const prev=window.cancelClosedFeed;
  window.cancelClosedFeed=(...args)=>{run=null;pending=null;receipt=null;return prev(...args);};
})();
