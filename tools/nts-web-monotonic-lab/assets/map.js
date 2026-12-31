"use strict";
const pageId=crypto.randomUUID();
const worker=new Worker("worker.js");
let booted=false, result=null;
worker.onmessage=e=>{
  if(e.data?.phase==="warm")booted=true;
  else if(e.data?.phase==="probe")result=e.data;
};
worker.postMessage({phase:"warm"});
window.clockLabWarm=()=>booted;
window.clockLabPage=id=>({phase:"probe",id,context:pageId,performance_us:Math.floor(performance.now()*1000),wall:Date.now()});
window.clockLabWorker=id=>{result=null;worker.postMessage({phase:"probe",id});return true;};
window.clockLabReceipt=id=>result?.id===id?result:null;
