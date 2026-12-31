/** Real bridge source; synthetic Worker transport and clocks, not Android or public network. */
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const path=process.argv[2];
const source=fs.readFileSync(path,"utf8");
let passed=0;
function test(name,fn){fn();passed++;console.log("PASS "+name);}
function setup(){
  let now=1766649602000;
  let workers=[];
  const panels=Object.fromEntries(["#live-diagnostic","#risk-shadow"].map(k=>[k,{textContent:""}]));
  const ctx={document:{querySelector:k=>panels[k]},closed:{textContent:""},strategy:{textContent:""},
    TextDecoder,Uint8Array,atob,Date:class extends Date{static now(){return now}},
    clearTimeout(){},setTimeout(){return 1;},window:{},
    Worker:class{
      constructor(){this.messages=[];this.terminated=false;workers.push(this);}
      postMessage(data){this.messages.push(structuredClone(data));}
      terminate(){this.terminated=true;}
      emit(data){this.onmessage?.({data});}
    }};
  ctx.window.beginClosedFeed=id=>{ctx.activeFeed={id,periods:{one:"frozen test input"}};};
  ctx.window.cancelClosedFeed=()=>{ctx.activeFeed=undefined;};
  vm.createContext(ctx);
  // Browser classic scripts share the Window global with function declarations.
  // A separate mock window hid the real WebView name collision.
  vm.runInContext("Object.assign(globalThis,window);window=globalThis",ctx);
  assert.equal(vm.runInContext("window===globalThis",ctx),true);
  vm.runInContext(source,ctx);
  const w=ctx.window;
  function start(id=17){
    w.beginClosedFeed(id);
    w.beginLiveEvidence(id,'{"synthetic":true}',false,false,true);
    assert.equal(workers.at(-1).messages[0].mode,"warm");
    return workers.at(-1);
  }
  function send(id,serial,mode,packet={wall:now,frames:[]}){
    const chunk=Buffer.from(JSON.stringify(packet)).toString("base64");
    w.beginRollingInput(id,serial,mode);w.pushRollingInput(id,serial,0,1,chunk);w.finishRollingInput(id,serial);
  }
  function initial(id=17){
    const worker=start(id);send(id,1,"rolling_start");
    assert.equal(worker.messages.at(-1).mode,"rolling_start");
    worker.emit({id,serial:1,stage:"rolling-started",ready:false,publish:false,accepted:true,next_frame:0});
    assert.equal(JSON.parse(w.takeRollingReceipt(id,1)).accepted,true);
    return worker;
  }
  return {w,start,send,initial,workers,panels,ctx,advance:ms=>{now+=ms}};
}
test("current initial receipt one-use, frozen pages only sent once",()=>{
  const h=setup(),worker=h.initial();
  assert.deepEqual(worker.messages.at(-1).periods,{one:"frozen test input"});
  assert.equal(h.ctx.activeFeed,undefined);
  assert.equal(h.w.takeRollingReceipt(17,1),null);
});
test("incremental request returns only bounded fields, exact serial",()=>{
  const h=setup(),worker=h.initial();
  h.advance(500);h.send(17,2,"rolling_step");
  worker.emit({id:17,serial:2,stage:"rolling-batch",ready:false,publish:false,accepted:true,next_frame:1,needs:["period:1m"],ticket:"must not leak"});
  assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,2)),{id:17,serial:2,stage:"rolling-batch",ready:false,publish:false,accepted:true,next_frame:1,needs:["period:1m"]});
  assert.equal(h.w.takeRollingReceipt(17,2),null);
});
test("fixed step diagnostics and actual wall are sanitized, never private",()=>{
  const h=setup(),worker=h.initial();h.send(17,2,"rolling_step");
  worker.emit({id:17,serial:2,stage:"rolling-batch",ready:false,publish:false,accepted:true,next_frame:1,needs:[],diagnostic:"MARKET_QUOTE_FUTURE",observed_wall:1766649602000,secret:"not allowed"});
  const r=JSON.parse(h.w.takeRollingReceipt(17,2));
  assert.equal(r.diagnostic,"MARKET_QUOTE_FUTURE");assert.equal(r.observed_wall,1766649602000);assert.equal(Object.hasOwn(r,"secret"),false);
  for(const [diagnostic,observed_wall] of [["READY",1766649602000],["PRIVATE_PROFILE",1766649602000],["MARKET_QUOTE_FUTURE","invalid"]]){
    const a=setup(),w=a.initial();a.send(17,2,"rolling_step");
    w.emit({id:17,serial:2,stage:"rolling-batch",ready:false,publish:false,accepted:true,next_frame:1,needs:[],diagnostic,observed_wall});
    assert.equal(w.terminated,true);
  }
});
test("wrong serial fails and terminates",()=>{
  const h=setup(),worker=h.initial();h.send(17,2,"rolling_step");
  worker.emit({id:17,serial:1,stage:"rolling-batch",ready:true,publish:false,accepted:true,next_frame:1,needs:[]});
  assert.equal(worker.terminated,true);assert.equal(JSON.parse(h.w.takeRollingReceipt(17,2)).failed,true);
});
test("unknown or duplicate refresh name denied",()=>{
  for(const needs of [["risk:unknown"],["period:1m","period:1m"]]){
    const h=setup(),worker=h.initial();h.send(17,2,"rolling_step");
    worker.emit({id:17,serial:2,stage:"rolling-batch",ready:false,publish:false,accepted:true,next_frame:1,needs});
    assert.equal(worker.terminated,true);
  }
});
test("strict in-flight sequencing, no action while batch pending",()=>{
  const h=setup(),worker=h.initial();h.send(17,2,"rolling_step");h.w.rollingAction(17,3,"rolling_prepare");
  assert.equal(worker.terminated,true);
});
test("explicit publication=true never passes",()=>{
  const h=setup(),worker=h.initial();h.send(17,2,"rolling_step");
  worker.emit({id:17,serial:2,stage:"rolling-batch",ready:true,publish:true,accepted:true,next_frame:1,needs:[]});
  assert.equal(worker.terminated,true);
});
test("positive private rollback payload is one-use and never rendered",()=>{
  const h=setup(),worker=h.initial();h.w.rollingAction(17,2,"rolling_prepare");
  worker.emit({id:17,serial:2,stage:"rolling-prepared",ready:false,publish:false,prepared:true});
  assert.equal(JSON.parse(h.w.takeRollingReceipt(17,2)).prepared,true);
  h.w.rollingAction(17,3,"rolling_finalize");
  const rehearsal={ticket:{price:"secret"},quote:{symbol:"BTC-USDT"},limits:{max_active:2},at:1766649602000};
  worker.emit({id:17,serial:3,stage:"rolling-finalized",ready:false,publish:false,decision_completed:true,independent_candidate:true,rehearsal,plan:{price:"secret"}});
  const r=JSON.parse(h.w.takeRollingReceipt(17,3));
  assert.equal(r.independent_candidate,true);assert.equal(Object.hasOwn(r,"plan"),false);
  assert.deepEqual(r.rehearsal,rehearsal);assert.equal(h.w.takeRollingReceipt(17,3),null);
  h.w.rollingDisplay(17,"candidate");assert.match(h.panels["#live-diagnostic"].textContent,/未开放/);
  assert.equal(h.panels["#live-diagnostic"].textContent.includes("secret"),false);
});
test("positive candidate requires bounded private payload",()=>{
  for(const rehearsal of [undefined,{ticket:{},limits:{},quote:{},at:"bad"},{ticket:{text:"x".repeat(120001)},limits:{},quote:{},at:1766649602000}]){
    const h=setup(),worker=h.initial();h.w.rollingAction(17,2,"rolling_finalize");
    worker.emit({id:17,serial:2,stage:"rolling-finalized",ready:false,publish:false,decision_completed:true,independent_candidate:true,rehearsal});
    assert.equal(worker.terminated,true);assert.equal(JSON.parse(h.w.takeRollingReceipt(17,2)).failed,true);
  }
});
test("negative finalization strips untrusted private fields",()=>{
  const h=setup(),worker=h.initial();h.w.rollingAction(17,2,"rolling_finalize");
  worker.emit({id:17,serial:2,stage:"rolling-finalized",ready:false,publish:false,decision_completed:true,independent_candidate:false,rehearsal:{ticket:{price:"secret"}}});
  assert.equal(Object.hasOwn(JSON.parse(h.w.takeRollingReceipt(17,2)),"rehearsal"),false);
});
test("incomplete decision cannot become a completed observation or positive candidate",()=>{
  const h=setup(),worker=h.initial();h.w.rollingAction(17,2,"rolling_finalize");
  worker.emit({id:17,serial:2,stage:"rolling-finalized",ready:false,publish:false,decision_completed:false,independent_candidate:false});
  const r=JSON.parse(h.w.takeRollingReceipt(17,2));
  assert.equal(r.decision_completed,false);assert.equal(r.independent_candidate,false);
  h.w.rollingDisplay(17,"incomplete");
  assert.match(h.panels["#live-diagnostic"].textContent,/不能视为观望结论/);
  for(const v of [{independent_candidate:false},{decision_completed:false,independent_candidate:true}]){
    const x=setup(),w=x.initial();x.w.rollingAction(17,2,"rolling_finalize");
    w.emit({id:17,serial:2,stage:"rolling-finalized",ready:false,publish:false,...v});
    assert.equal(w.terminated,true);
  }
});
test("expired incremental raw capture stops before worker sees it",()=>{
  const h=setup(),worker=h.initial();h.advance(2001);
  const before=worker.messages.length;h.send(17,2,"rolling_step",{wall:1766649602000,frames:[]});
  assert.equal(worker.messages.length,before);assert.equal(worker.terminated,true);
});
test("generation cancel destroys exact worker; old receipt cannot resurrect",()=>{
  const h=setup(),worker=h.initial();h.w.cancelClosedFeed();
  assert.equal(worker.terminated,true);h.start(18);
  worker.emit({id:17,serial:2,stage:"rolling-batch",ready:true,publish:false,accepted:true,next_frame:1,needs:[]});
  assert.equal(JSON.parse(h.w.takeRollingReceipt(17,2)).failed,true);
});
test("missing initial profile cannot start",()=>{
  const h=setup();h.w.beginClosedFeed(17);h.w.beginLiveEvidence(17,"",false,false,true);
  assert.equal(h.workers.length,0);assert.equal(JSON.parse(h.w.takeRollingReceipt(17,1)).failed,true);
});
test("volume-recovery receipt accounts for exact one-use incident coordinate",()=>{
  const h=setup(),worker=h.start();
  const open=1766649240000, packet={wall:1766649602000,frames:[],volumeRecovery:[{period:"1m",open,priorReceipt:open+1000}]};
  h.send(17,1,"rolling_start",packet);
  assert.deepEqual(worker.messages.at(-1).packet.volumeRecovery,packet.volumeRecovery);
  worker.emit({id:17,serial:1,stage:"rolling-started",ready:false,publish:false,accepted:true,next_frame:0,
    volume_recovery:{confirmed:["1m:"+open],outside:[]}});
  assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,1)).volume_recovery,{confirmed:["1m:"+open],outside:[]});
  assert.equal(h.w.takeRollingReceipt(17,1),null);
});
test("absent, wrong, duplicate, or unauthorized volume proof terminates",()=>{
  const open=1766649240000;
  for(const proof of [undefined,{confirmed:["30m:"+open],outside:[]},{confirmed:["1m:"+(open+60000)],outside:[]},{confirmed:["1m:"+open],outside:["1m:"+open]}]){
    const h=setup(),worker=h.start();
    h.send(17,1,"rolling_start",{wall:1766649602000,frames:[],volumeRecovery:[{period:"1m",open,priorReceipt:open+1000}]});
    worker.emit({id:17,serial:1,stage:"rolling-started",ready:false,publish:false,accepted:true,next_frame:0,volume_recovery:proof});
    assert.equal(worker.terminated,true);
  }
  const h=setup(),worker=h.start();h.send(17,1,"rolling_start");
  worker.emit({id:17,serial:1,stage:"rolling-started",ready:false,publish:false,accepted:true,next_frame:0,volume_recovery:{confirmed:["1m:"+open],outside:[]}});
  assert.equal(worker.terminated,true);
});
test("same timestamp in two periods requires both exact proof keys",()=>{
  const h=setup(),worker=h.start(),open=1766647800000;
  h.send(17,1,"rolling_start",{wall:1766649602000,frames:[],volumeRecovery:[
    {period:"1m",open,priorReceipt:open+1000},{period:"30m",open,priorReceipt:open+1000}]});
  worker.emit({id:17,serial:1,stage:"rolling-started",ready:false,publish:false,accepted:true,next_frame:0,
    volume_recovery:{confirmed:["30m:"+open,"1m:"+open],outside:[]}});
  assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,1)).volume_recovery,{confirmed:["30m:"+open,"1m:"+open],outside:[]});
});
const safeAnalysis={at:1766649602000,as_of:1766649601900,reason:"关键周期冲突",periods:[-1,0,1,0,1,0,-1,0],families:[0,0,0,0,0,0]};
test("summary is native-ack display only, exact bounded scope and revoked by gate",()=>{
  const h=setup(),worker=h.initial();
  h.w.rollingAction(17,2,"rolling_finalize");
  worker.emit({id:17,serial:2,stage:"rolling-finalized",ready:false,publish:false,decision_completed:true,independent_candidate:false,analysis:safeAnalysis});
  assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,2)).analysis,safeAnalysis);
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
  h.w.rollingAnalysis(17,safeAnalysis);
  assert.match(h.ctx.strategy.textContent,/关键周期冲突/);
  assert.match(h.ctx.strategy.textContent,/1w/);
  h.w.rollingDisplay(17,"checking");
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
});
test("wrong run, expired or extra-fields summary cannot appear",()=>{
  const h=setup();h.initial();
  h.w.rollingAnalysis(18,safeAnalysis);
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
  h.w.rollingAnalysis(17,{...safeAnalysis,ticket:"secret"});
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突|secret/);
  h.advance(2001);h.w.rollingAnalysis(17,safeAnalysis);
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
});
test("incomplete worker decision cannot carry analysis",()=>{
 const h=setup(),worker=h.initial();h.w.rollingAction(17,2,"rolling_finalize");
 worker.emit({id:17,serial:2,stage:"rolling-finalized",ready:false,publish:false,decision_completed:false,independent_candidate:false,analysis:safeAnalysis});
 assert.equal(worker.terminated,true);
});
test("all blocked display states and native explicit clear revoke actual global summary",()=>{
  const h=setup();h.initial();
  for(const state of ["checking","incomplete","waiting"]){
    h.w.rollingAnalysis(17,safeAnalysis);
    assert.match(h.ctx.strategy.textContent,/关键周期冲突/);
    h.w.rollingDisplay(17,state);
    assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
  }
  h.w.rollingAnalysis(17,safeAnalysis);
  h.w.clearRollingAnalysis(18);
  assert.match(h.ctx.strategy.textContent,/关键周期冲突/);
  h.w.clearRollingAnalysis(17);
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
  h.w.rollingAnalysis(17,safeAnalysis);
  h.w.endRollingRun(17);
  assert.doesNotMatch(h.ctx.strategy.textContent,/关键周期冲突/);
});
test("initial pacing denial reaches native with fixed code only",()=>{
  const h=setup(),w=h.start();h.send(17,1,"rolling_start");
  w.emit({id:17,serial:1,stage:"failed",publish:false,reason:"INITIAL_REST_PACING",profile:"private"});
  assert.equal(w.terminated,true);
  assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,1)),{failed:true,reason:"INITIAL_REST_PACING"});
});
test("unknown, wrong serial, or publication-bearing denial cannot inject diagnostics",()=>{
  for(const data of [{serial:1,reason:"private"},{serial:2,reason:"INITIAL_REST_PACING"},
                     {serial:1,reason:"INITIAL_REST_PACING",publish:true}]){
    const h=setup(),w=h.start();h.send(17,1,"rolling_start");
    w.emit({id:17,stage:"failed",publish:false,...data});
    assert.equal(w.terminated,true);
    assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,1)),{failed:true,reason:"PANE_PROTOCOL"});
  }
});
test("strict gate preserves only fixed first-cause and exact serial",()=>{
  for(const [diagnostic,expected] of [["PAIR_1m_MISMATCH","PAIR_1m_MISMATCH"],["MARKET_QUOTE_FUTURE","MARKET_QUOTE_FUTURE"],
      ["MARKET_COHERENCE","MARKET_COHERENCE"],["INSPECTION_PROFILE","INSPECTION_PROFILE"],["leak private","UNKNOWN"],["MARKET_COHERENCE\n","UNKNOWN"]]){
    const h=setup(),w=h.start();h.send(17,1,"rolling_start");
    w.emit({id:17,serial:1,stage:"failed",publish:false,reason:"INITIAL_STRICT_GATE",diagnostic,profile:"private"});
    assert.equal(w.terminated,true);
    assert.deepEqual(JSON.parse(h.w.takeRollingReceipt(17,1)),{failed:true,reason:"INITIAL_STRICT_GATE",diagnostic:expected});
  }
});
console.log("rolling pane checks: "+passed);
