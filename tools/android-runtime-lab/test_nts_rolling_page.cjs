"use strict";
// Synthetic local state control only. No actual WebView, clock, market.
const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
const src=fs.readFileSync(require("node:path").join(__dirname,"nts-rolling-page.js"),"utf8");
function fixture(){
  let instance;
  class Worker{constructor(){instance=this;this.sent=[];this.stopped=false;}postMessage(x){this.sent.push(x);}terminate(){this.stopped=true;}}
  const w={};vm.runInNewContext(src,{window:w,Worker,atob,TextDecoder,Uint8Array});
  return {w,worker:instance};
}
{
  const {w,worker}=fixture();
  assert.equal(w.ntsRollingBegin(1,"warm"),true);assert.equal(w.ntsRollingDispatch(1,0,1000,1700000000000),true);
  for(let i=0;i<20;i++)assert.equal(w.ntsRollingReceipt(1),null);
  assert.equal(worker.sent.length,1,"same receipt polling never dispatches again");
  worker.onmessage({data:{id:1,result:{warm:true,ready:false,publish:false}}});
  assert.equal(w.ntsRollingReceipt(1).warm,true);
  assert.equal(w.ntsRollingStop(),true);assert.equal(w.ntsRollingReceipt(1),null);assert.equal(worker.stopped,true);
  assert.equal(w.ntsRollingBegin(2,"warm"),false);
}
{
  const {w,worker}=fixture();assert(w.ntsRollingBegin(1,"warm"));assert(w.ntsRollingDispatch(1,0,1000,1700000000000));
  worker.onerror();assert.equal(w.ntsRollingReceipt(1).refused,true);assert.equal(w.ntsRollingReceipt(1).publish,false);
  assert.equal(worker.sent.length,1);assert.equal(w.ntsRollingStop(),true);assert.equal(w.ntsRollingReceipt(1),null);
}
{
  const {w,worker}=fixture();assert(w.ntsRollingBegin(1,"warm"));assert(w.ntsRollingDispatch(1,0,1000,1700000000000));
  worker.onmessage({data:{id:99,result:{warm:true}}});assert.equal(w.ntsRollingReceipt(1).refused,true);
  assert.equal(worker.stopped,true);
}
console.log("PASS 3 synthetic exact serial/receipt polling/worker error controls; no Android runtime.");
