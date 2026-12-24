import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const dir = mkdtempSync(join(tmpdir(), "btc-runtime-browser-"));
const browser = spawn(process.env.LAB_CHROME || "google-chrome", [
  "--headless", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--disable-background-networking",
  "--no-first-run", `--user-data-dir=${dir}`, "--remote-debugging-port=9223", process.argv[2],
], { stdio: "ignore" });
let ws;
const pause = () => new Promise(r => setTimeout(r, 250));
async function until(fn, timeout = 25000) {
  const end=Date.now()+timeout;
  while(Date.now()<end) {
    try { const value=await fn(); if(value) return value; } catch {}
    await pause();
  }
  throw Error("Timed out waiting for browser self-test");
}
try {
  const tab=await until(async () => (await (await fetch("http://127.0.0.1:9223/json/list")).json())
    .find(t=>t.type==="page" && t.url.startsWith(process.argv[2])));
  ws=new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{
    ws.addEventListener("open",resolve,{once:true});
    ws.addEventListener("error",reject,{once:true});
  });
  let count=0;
  const pending=new Map(), errors=[];
  ws.addEventListener("message",e=>{
    const x=JSON.parse(e.data);
    if(x.method==="Runtime.exceptionThrown") errors.push(x.params.exceptionDetails);
    if(x.method==="Log.entryAdded" && x.params.entry.level==="error") errors.push(x.params.entry.text);
    if(x.id && pending.has(x.id)){
      pending.get(x.id)(x.result);
      pending.delete(x.id);
    }
  });
  const call=(method,params={})=>new Promise(resolve=>{
    const id=++count; pending.set(id,resolve);
    ws.send(JSON.stringify({id,method,params}));
  });
  await call("Emulation.setDeviceMetricsOverride",{width:360,height:440,deviceScaleFactor:2,mobile:true});
  await call("Runtime.enable");
  await call("Log.enable");
  const evaluate=async expression=>(await call("Runtime.evaluate",{expression,returnByValue:true}))?.result?.value;
  const initial=await until(()=>evaluate(`(() => {
    const s=document.querySelector("#status"), b=document.querySelector("#run");
    return s && b && (!b.disabled || s.textContent.includes("没有加载成功")) ? s.textContent : "";
  })()`));
  assert.match(initial,/已加载/,JSON.stringify(errors));
  await evaluate('document.querySelector("#run").click()');
  const result=await until(()=>evaluate(`(() => {
    const t=document.querySelector("#status").textContent;
    return /自检通过|自检失败/.test(t) ? t : "";
  })()`));
  assert.match(result,/自检通过/,JSON.stringify(errors));
  assert.match(result,/缺失最新 1m 收盘 K 线：已阻断策略/);
  console.log(result);

  assert.equal(await evaluate('document.querySelector("#stream-button")'),null);
  assert.equal(await evaluate('[...document.scripts].some(s=>s.src.includes("socket-check"))'),false);
  const fixture=JSON.parse(await (await import("node:fs/promises")).readFile(process.argv[3],"utf8"));
  async function load(f){
    await evaluate(`Date.now=()=>${f.at};window.beginClosedFeed(1)`);
    for(const [period,rows] of Object.entries(f.periods)){
      await evaluate(`window.pushClosedFeed(1,${JSON.stringify(period)},${JSON.stringify(JSON.stringify(rows))},${JSON.stringify(f.failures?.[period]??"")})`);
    }
    await evaluate(`window.finishClosedFeed(1,${f.at})`);
  }
  await load(fixture);
  const closed=await evaluate('document.querySelector("#closed-feed").textContent');
  const strategy=await evaluate('document.querySelector("#strategy-observation").textContent');
  for(const period of Object.keys(fixture.periods)) assert.match(closed,new RegExp(period+"：[^\\n]*240 根收盘"));
  assert.match(strategy,/未开放策略单/);
  assert.doesNotMatch(strategy,/建议入场|止损价格|止盈价格/);
  const partial=structuredClone(fixture);
  partial.periods['1m']=[];partial.failures={'1m':'网络异常或超时'};
  await load(partial);
  assert.match(await evaluate('document.querySelector("#closed-feed").textContent'),/1m：不可用.*网络异常或超时/);
  assert.match(await evaluate('document.querySelector("#strategy-observation").textContent'),/全局阻断/);
  await evaluate('window.cancelClosedFeed();document.documentElement.dataset.theme="dark"');
  assert.match(await evaluate('document.querySelector("#closed-feed").textContent'),/已失效/);
  assert.equal(await evaluate('getComputedStyle(document.body).backgroundColor'),"rgb(17, 31, 48)");
  if(process.argv[4]){
    const live=JSON.parse(await (await import("node:fs/promises")).readFile(process.argv[4],"utf8"));
    async function loadLive(f,omit=false,profile){
      await evaluate(`Date.now=()=>${f.packet.wall};window.beginClosedFeed(42);window.beginLiveEvidence(42,${JSON.stringify(profile?JSON.stringify(profile):"")})`);
      for(const [period,rows] of Object.entries(f.periods))
        await evaluate(`window.pushClosedFeed(42,${JSON.stringify(period)},${JSON.stringify(JSON.stringify(rows))},"")`);
      const encoded=Buffer.from(JSON.stringify(f.packet),"utf8").toString("base64");
      // Deliberately exercise multiple chunks like the Android adapter.
      const chunks=encoded.match(/.{1,128}/g);
      for(let i=0;i<chunks.length-(omit?1:0);i++)
        await evaluate(`window.pushLiveEvidenceChunk(42,${i},${chunks.length},${JSON.stringify(chunks[i])})`);
      await evaluate("window.finishLiveEvidence(42)");
      return await evaluate('document.querySelector("#live-diagnostic").textContent');
    }
    async function loadPrefix(packet,id,omit=false,stale=false){
      await evaluate(`Date.now=()=>${packet.wall+(stale?6001:0)};window.beginClosedFeed(${id});window.beginLiveEvidence(${id});window.beginLivePrefix(${id})`);
      const chunks=Buffer.from(JSON.stringify(packet),"utf8").toString("base64").match(/.{1,128}/g);
      for(let i=0;i<chunks.length-(omit?1:0);i++)
        await evaluate(`window.pushLivePrefixChunk(${id},${i},${chunks.length},${JSON.stringify(chunks[i])})`);
      await evaluate(`window.finishLivePrefix(${id})`);
      return await evaluate(`window.livePrefixReceipt(${id})`);
    }
    const prefix=structuredClone(live.packet);
    prefix.frames=prefix.frames.slice(0,10);prefix.riskInputs={};
    assert.equal(await loadPrefix(prefix,40),"继续读取");
    assert.equal(await evaluate("window.liveDiagnosticReceipt(40)"),null);
    assert.equal(await evaluate("window.livePrefixReceipt(39)"),null);
    await evaluate("window.cancelClosedFeed()");
    assert.equal(await evaluate("window.livePrefixReceipt(40)"),null);
    const corrupt=structuredClone(live.packet);corrupt.frames[10].raw="SECRET_PREFIX_TEST";
    const prefixFailure=await loadPrefix(corrupt,40);
    assert.match(prefixFailure,/第 11 条WebSocket消息核验失败/);
    assert.doesNotMatch(prefixFailure,/SECRET_PREFIX_TEST/);
    assert.match(await loadPrefix(prefix,40,true),/不完整或超时/);
    assert.match(await loadPrefix(prefix,40,false,true),/不完整或超时/);
    console.log("Initial WS parser: positive prefix, corrupt frame, wrong run, cancellation, missing chunk and expired capture verified; no strategy readiness.");
    const pass=await loadLive(live);
    assert.match(pass,/采集时准入通过/);
    assert.equal(await evaluate("window.liveDiagnosticReceipt(42)"),pass);
    assert.equal(await evaluate("window.liveDiagnosticReceipt(41)"),null);
    assert.equal(await evaluate('document.querySelector("#live-diagnostic").getBoundingClientRect().top<200'),true);
    assert.equal(await evaluate('document.querySelector("#closed-feed").getBoundingClientRect().top>document.querySelector("#live-diagnostic").getBoundingClientRect().top'),true);
    assert.equal(await evaluate('document.documentElement.scrollHeight>innerHeight'),true);
    assert.equal(await evaluate('(()=>{scrollTo(0,document.documentElement.scrollHeight);return scrollY>0})()'),true);
    await evaluate('scrollTo(0,0)');
    const bad=structuredClone(live);bad.packet.frames.pop();
    const fail=await loadLive(bad);
    assert.match(fail,/实时准入未通过/);
    assert.equal(await evaluate("window.liveDiagnosticReceipt(42)"),fail);
    const invalidFrame=structuredClone(live);
    invalidFrame.packet.frames[10].raw="SECRET_TEST_ONLY_not_json";
    const detail=await loadLive(invalidFrame);
    assert.match(detail,/第 11 条WebSocket消息核验失败 · WebSocket消息不是合法JSON/);
    assert.doesNotMatch(detail,/SECRET_TEST_ONLY/);
    assert.match(detail,/真实策略发布未开放/);
    assert.equal(await evaluate("window.liveDiagnosticReceipt(42)"),detail);
    const missing=await loadLive(live,true);
    assert.match(missing,/证据不完整/);
    assert.equal(await evaluate("window.liveDiagnosticReceipt(42)"),missing);
    await evaluate("window.beginClosedFeed(43);window.beginLiveEvidence(43)");
    assert.equal(await evaluate("window.liveDiagnosticReceipt(42)"),null);
    assert.equal(await evaluate("window.liveDiagnosticReceipt(43)"),null);
    await evaluate('window.failLiveEvidence(43,"九频道或心跳未确认")');
    assert.match(await evaluate("window.liveDiagnosticReceipt(43)"),/九频道或心跳未确认/);
    await evaluate("window.cancelClosedFeed()");
    assert.equal(await evaluate("window.liveDiagnosticReceipt(43)"),null);
    console.log("Small viewport: live diagnostic first, scrollable; same-run terminal pass/fail/missing receipts, stale and cancelled receipts rejected.");
    await loadLive(live,false,live.profile);
    const shadow=await until(()=>evaluate(`(()=>{
      const t=document.querySelector("#risk-shadow").textContent;
      return /采集时影子核验|引擎不可用|未启动|超时/.test(t)?t:"";
    })()`),35000);
    assert.match(shadow,/采集时影子核验：无合格候选或风控拒绝/);
    assert.doesNotMatch(shadow,/USDT|止损价格|仓位/);
    await loadLive(live,false,{...live.profile,capital:"NaN"});
    const rejected=await until(()=>evaluate(`(()=>{
      const t=document.querySelector("#risk-shadow").textContent;
      return /采集时影子核验|引擎不可用|未启动|超时/.test(t)?t:"";
    })()`),35000);
    assert.match(rejected,/未配置或配置无效/);
    await evaluate('window.cancelClosedFeed()');
    assert.match(await evaluate('document.querySelector("#live-diagnostic").textContent'),/未进行/);
    assert.match(await evaluate('document.querySelector("#risk-shadow").textContent'),/未选择/);
    console.log("Local worker: pinned Pydantic shadow, invalid profile rejected, no private values or strategy exported.");
    // Two recorded snapshots, same session, fresh new trade after analysis.
    // All input data in this browser test are synthetic.
    const dual=structuredClone(live);
    for(const pair of Object.values(dual.periods)){
      pair[0].rows.forEach((row,j)=>{
        const close=100+j/10+(j%17)/5;
        Object.assign(row,{open:String(close),high:String(close+1),low:String(close-1),close:String(close),volume:100+j%17});
      });
      pair[1].rows=structuredClone(pair[0].rows);
    }
    async function sendPacket(packet,second){
      const encoded=Buffer.from(JSON.stringify(packet),"utf8").toString("base64");
      const chunks=encoded.match(/.{1,32768}/g);
      if(second)await evaluate("window.beginLiveFinalize(99)");
      for(let i=0;i<chunks.length;i++)
        await evaluate(`window.${second?"pushLiveFinalizeChunk":"pushLiveEvidenceChunk"}(99,${i},${chunks.length},${JSON.stringify(chunks[i])})`);
      await evaluate(`window.${second?"finishLiveFinalize":"finishLiveEvidence"}(99)`);
    }
    async function firstPhase(){
      await evaluate(`Date.now=()=>${dual.packet.wall};window.beginClosedFeed(99);window.beginLiveEvidence(99,${JSON.stringify(JSON.stringify(dual.profile))},true)`);
      for(const [period,rows] of Object.entries(dual.periods))
        await evaluate(`window.pushClosedFeed(99,${JSON.stringify(period)},${JSON.stringify(JSON.stringify(rows))},"")`);
      await sendPacket(dual.packet,false);
      const phase=await until(()=>evaluate('(["prepared","done","failed"].includes(window.liveHandshakeState(99))?window.liveHandshakeState(99):"")'),35000);
      assert.equal(phase,"prepared");
    }
    const next=structuredClone(dual.packet);
    next.wall+=100;next.elapsed+=100;
    next.frames.push({wall:next.wall,elapsed:next.elapsed,raw:JSON.stringify({code:0,dataType:"BTC-USDT@trade",data:[{s:"BTC-USDT",p:"101",q:"1",t:"2",T:next.wall}]})});
    await firstPhase();
    await evaluate(`Date.now=()=>${next.wall}`);
    await sendPacket(next,true);
    await until(()=>evaluate('window.liveHandshakeState(99)==="done"'));
    assert.equal(await evaluate('window.takePrivateRehearsal(99)'),null);
    assert.match(await evaluate('document.querySelector("#risk-shadow").textContent'),/无合格候选或风控拒绝|行情或结构变化/);
    await evaluate('window.finishNativeRehearsal(99,"无候选或已阻断")');
    assert.match(await evaluate('document.querySelector("#risk-shadow").textContent'),/未发布真实策略/);
    assert.match(await evaluate("window.liveDiagnosticReceipt(99)"),/无候选或已阻断/);
    await firstPhase();
    const wrong=structuredClone(next);wrong.session++;
    await evaluate(`Date.now=()=>${wrong.wall}`);
    await sendPacket(wrong,true);
    await until(()=>evaluate('window.liveHandshakeState(99)==="done"'));
    assert.equal(await evaluate('window.takePrivateRehearsal(99)'),null);
    assert.match(await evaluate('document.querySelector("#risk-shadow").textContent'),/会话、历史或风险证据变化/);
    await evaluate('window.cancelClosedFeed()');
    assert.equal(await evaluate('window.liveHandshakeState(99)'),"failed");
    console.log("Two-phase module worker: later same-session recording checked; substituted session blocked, one-use private output absent for no-candidate case.");
    console.log("Native-shaped replay in bundled browser: complete recording passes; missing WS period, missing chunk, cancellation blocked. No strategy publication.");
  }
  console.log("Integrated pane: no second ticker, 8 synthetic closed periods, six-family observation only, cancellation clears, dark theme applied.");
} finally {
  ws?.close();
  browser.kill();
  await new Promise(resolve=>{ browser.once("exit",resolve); setTimeout(resolve,500).unref(); });
  rmSync(dir,{recursive:true,force:true,maxRetries:3});
}
