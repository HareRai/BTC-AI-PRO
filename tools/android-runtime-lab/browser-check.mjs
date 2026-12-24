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
  await evaluate(`window.__t0=window.setTimeout;window.__i0=window.setInterval;
    window.setTimeout=(fn,ms,...args)=>{if(ms>=12000)window.__watch=ms;return window.__t0(fn,ms,...args)};
    window.setInterval=(fn,ms,...args)=>{if(ms===500)window.__checkExpiry=fn;return window.__i0(fn,ms,...args)};
    window.WebSocket = class {
    constructor(url){
      this.url=url;window.testSocket=this; this.sent=[];
      setTimeout(()=>this.onopen?.(),0);
    } send(v){this.sent.push(v)} close(){this.closed=true}
  };
  document.querySelector("#stream-button").click()`);
  await until(()=>evaluate('window.testSocket?.sent?.length'));
  assert.equal(await evaluate('window.testSocket.url'),"wss://open-api-swap.bingx.com/swap-market");
  await evaluate('window.testSocket.onmessage({data:JSON.stringify({id:"btc-price-display",code:0})})');
  await until(()=>evaluate('document.querySelector("#stream-price").textContent.includes("已连接")'));
  assert.equal(await evaluate('window.__watch'),25000);
  await evaluate(`window.testFrame=(at)=>JSON.stringify(
    {code:0,dataType:"BTC-USDT@lastPrice",data:{s:"BTC-USDT",c:"100.25",E:at}});
    window.testSocket.onmessage({data:window.testFrame(Date.now()-20000)})`);
  await pause();
  assert.doesNotMatch(await evaluate('document.querySelector("#stream-price").textContent'),/100.25/);
  await evaluate('window.testSocket.onmessage({data:window.testFrame(Date.now()-4)})');
  await until(()=>evaluate('document.querySelector("#stream-price").textContent.includes("100.25")'));
  await evaluate(`(async()=>{
    const frame=JSON.stringify({code:0,dataType:"BTC-USDT@lastPrice",data:{s:"BTC-USDT",c:"100.75",E:Date.now()}});
    const zip=await new Response(new Blob([frame]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
    await window.testSocket.onmessage({data:zip});
  })()`);
  await until(()=>evaluate('document.querySelector("#stream-price").textContent.includes("100.75")'));
  await evaluate(`window.testSocket.onmessage({data:JSON.stringify({code:0,dataType:"BTC-USDT@lastPrice",data:{s:"BTC-USDT",c:"999",E:Date.now()+1000}})})`);
  await pause();
  assert.doesNotMatch(await evaluate('document.querySelector("#stream-price").textContent'),/999/);
  await until(()=>evaluate('window.testSocket.sent.length===2'));
  await evaluate('window.testSocket.onmessage({data:JSON.stringify({id:"btc-trade-display",code:0})})');
  await evaluate(`window.tradeFrame=(time,symbol,price,id)=>JSON.stringify({code:0,dataType:"BTC-USDT@trade",
      data:[{s:symbol,T:time,p:price,q:"0.001",t:id}]});
    window.testSocket.onmessage({data:window.tradeFrame(Date.now(),"ETH-USDT","998","111")})`);
  await pause();
  assert.doesNotMatch(await evaluate('document.querySelector("#stream-price").textContent'),/998/);
  await evaluate('window.testSocket.onmessage({data:window.tradeFrame(Date.now(),"BTC-USDT","102.25","112")})');
  await until(()=>evaluate('document.querySelector("#stream-price").textContent.includes("102.25")'));
  assert.match(await evaluate('document.querySelector("#stream-price").textContent'),/逐笔成交/);
  await evaluate('window.testSocket.onmessage({data:window.testFrame(Date.now())})');
  await pause();
  assert.match(await evaluate('document.querySelector("#stream-price").textContent'),/102.25/);
  await evaluate('window.testSocket.onmessage({data:window.tradeFrame(Date.now()-30000,"BTC-USDT","997","113")})');
  await pause();
  assert.doesNotMatch(await evaluate('document.querySelector("#stream-price").textContent'),/997/);
  await evaluate('window.__tradeTestNow=Date.now;const testTime=Date.now();Date.now=()=>testTime+2500;window.testSocket.onmessage({data:window.testFrame(Date.now())})');
  await until(()=>evaluate('document.querySelector("#stream-price").textContent.includes("100.25")'));
  assert.match(await evaluate('document.querySelector("#stream-price").textContent'),/最新价推送/);
  // Keep the controlled clock monotonic for the subsequent expiry test.
  console.log("Synthetic trade path: valid BTC print preferred, wrong/stale trades rejected, newest-price fallback works.");
  await evaluate('window.testSocket.onmessage({data:"Ping"})');
  await until(()=>evaluate('window.testSocket.sent.includes("Pong")'));
  assert.equal(await evaluate('window.__watch'),25000);
  // Verify age and recent-change telemetry advance without another incoming frame.
  await evaluate('window.__diagNow=Date.now;const diagTime=Date.now();Date.now=()=>diagTime+6000;window.__checkExpiry()');
  assert.match(await evaluate('document.querySelector("#stream-debug").textContent'),/最近5秒价格变化 0 次/);
  assert.match(await evaluate('document.querySelector("#stream-debug").textContent'),/最新有效行情年龄 6[0-9]{3}ms/);
  const diagnosticsBeforeExpiry=await evaluate('document.querySelector("#stream-debug").textContent');
  assert.match(diagnosticsBeforeExpiry,/心跳 1/);
  assert.match(diagnosticsBeforeExpiry,/未来 1/);
  assert.match(diagnosticsBeforeExpiry,/过期 2/);
  assert.match(diagnosticsBeforeExpiry,/有效接纳 4/);
  await evaluate('Date.now=window.__diagNow');
  await evaluate('window.__origNow=Date.now; const simNow=Date.now(); Date.now=()=>simNow+16000; window.__checkExpiry()');
  assert.match(await evaluate('document.querySelector("#stream-price").textContent'),/过期，已隐藏/);
  assert.notEqual(await evaluate('window.testSocket.closed'),true); // expiry is not a reconnect
  assert.match(await evaluate('document.querySelector("#stream-debug").textContent'),/有效接纳 4/);
  assert.match(await evaluate('document.querySelector("#stream-debug").textContent'),/最新有效行情年龄 暂无/);
  console.log("Diagnostics: live age and five-second change count, reason counters retained across expiry.");
  await evaluate('Date.now=window.__origNow;window.stopPublicTicker()');
  assert.doesNotMatch(await evaluate('document.querySelector("#stream-price").textContent'),/100.25|102.25/);
  assert.equal(await evaluate('window.testSocket.closed'),true);
  console.log("Synthetic socket lifecycle: stale/future rejected, fresh plain/gzip shown, heartbeat answered, expiry hides without reconnect, close clears quote.");

} finally {
  ws?.close();
  browser.kill();
  await new Promise(resolve=>{ browser.once("exit",resolve); setTimeout(resolve,500).unref(); });
  rmSync(dir,{recursive:true,force:true,maxRetries:3});
}
