import {publicPriceSocketUrl,publicPriceTopic,parsePublicTick} from "./publicMarketSocket.js";
const label=document.querySelector("#stream-price"), button=document.querySelector("#stream-button");
const LIMIT=8192;
let active=false, socket, latest, watchdog, ticker, reconnect, retries=0, generation=0, lastStamp=0;
let lastTradeAt=0, lastTradeStamp=0, paint, changes=[];
const tradeTopic="BTC-USDT@trade", lastId="btc-price-display", tradeId="btc-trade-display";
const OPEN_TIMEOUT=12000, TRANSPORT_TIMEOUT=25000;
function clear(message){
  latest=undefined; changes=[]; cancelAnimationFrame(paint); paint=undefined; label.textContent=message;
}
function stop(){
  active=false; generation++; lastStamp=0; lastTradeAt=0; lastTradeStamp=0;
  clearTimeout(watchdog);clearTimeout(reconnect);clearInterval(ticker);
  if(socket){const prior=socket;socket=undefined;try{prior.close()}catch{}}
  clear("实时跳价未连接或已清除。");
  button.textContent="连接实时跳价测试";
}
window.stopPublicTicker=stop;
document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});
async function decode(frame){
  if(typeof frame==="string")return frame.length<=LIMIT?frame:null;
  if(!(frame instanceof ArrayBuffer)||frame.byteLength>LIMIT)return null;
  const data=new Uint8Array(frame);
  if(data[0]!==31 || data[1]!==139)return new TextDecoder("utf-8",{fatal:true}).decode(data);
  const reader=new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip")).getReader();
  let size=0;const chunks=[];
  try{
    while(true){const {done,value}=await reader.read();if(done)break;
      size+=value.byteLength;if(size>LIMIT){await reader.cancel();return null;}chunks.push(value);}
  }finally{reader.releaseLock();}
  const bytes=new Uint8Array(size);let offset=0;
  for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
  return new TextDecoder("utf-8",{fatal:true}).decode(bytes);
}
function parseTradeFrame(message,now) {
  const envelope=JSON.parse(message);
  if(envelope?.code!==0||envelope.dataType!==tradeTopic||!Array.isArray(envelope.data)||
      envelope.data.length===0||envelope.data.length>128)return undefined;
  let best;
  for(const row of envelope.data){
    if(row?.s!=="BTC-USDT"||!Number.isSafeInteger(row.T)||row.T<=1500000000000||
        row.T>now||now-row.T>15000)continue;
    if(!["string","number"].includes(typeof row.p)||!["string","number"].includes(typeof row.q))continue;
    const price=String(row.p), qty=String(row.q);
    if(!/^\d{1,12}(\.\d{1,12})?$/.test(price)||Number(price)<=0||
        !/^\d{1,12}(\.\d{1,12})?$/.test(qty)||Number(qty)<=0)continue;
    if(typeof row.t!=="string"&&!Number.isSafeInteger(row.t))continue;
    if(!/^\d+$/.test(String(row.t)))continue;
    if(!best||row.T>best.time)best={price,time:row.T};
  }
  return best;
}
function paintLatest(){
  if(paint!==undefined)return;
  paint=requestAnimationFrame(()=>{
    paint=undefined;
    if(!active||!latest)return;
    const current=Date.now(), age=current-latest.time;
    if(age<0||age>15000){clear("实时报价过期，已隐藏；正在等待新报价。");return;}
    changes=changes.filter(t=>current-t<=5000);
    label.textContent="BingX WebSocket 实时报价："+latest.price+" USDT  ·  "+latest.source+
      "  ·  最近5秒接纳 "+(changes.length===500?"≥500":changes.length)+" 次价格变化 · 数据距今 "+age+"ms  ·  仅显示，不用于策略发布";
  });
}
function acceptTick(tick,source,now){
  if(!tick||tick.time>now)return false;
  if(source==="逐笔成交"){
    if(tick.time<=lastTradeStamp)return false;
    lastTradeStamp=tick.time;
    if(now-tick.time<=2000)lastTradeAt=now;
  }else if(lastTradeAt && now-lastTradeAt<2000){
    // Prefer fresh exchange trades, do not alternate different time semantics.
    return false;
  }
  if(tick.time<=lastStamp)return false;
  lastStamp=tick.time;
  changes=changes.filter(t=>now-t<=5000);
  if(latest&&latest.price!==tick.price){changes.push(now);if(changes.length>500)changes.shift();}
  latest={...tick,source};retries=0;paintLatest();return true;
}
function start(){
  if(!active)return;
  const token=++generation;
  label.textContent="连接 BingX 公共 WebSocket…";
  let ws;
  try{ws=new WebSocket(publicPriceSocketUrl);socket=ws;ws.binaryType="arraybuffer";}
  catch{retry(token,"连接建立失败");return;}
  const current=()=>active&&token===generation&&socket===ws;
  const confirmed=new Set();
  // The connection watchdog tracks recognized traffic. It cannot make a
  // missing or stale quote fresh. Quote expiry has a separate 15s timer.
  const arm=delay=>{clearTimeout(watchdog);watchdog=setTimeout(()=>{
    if(current())retry(token,confirmed.size?"心跳或有效消息超时":"连接或订阅确认超时");
  },delay);};
  arm(OPEN_TIMEOUT);
  ws.onopen=()=>{if(current()){
    label.textContent="正在确认行情订阅…";
    arm(OPEN_TIMEOUT);
    try{ws.send(JSON.stringify({id:lastId,reqType:"sub",dataType:publicPriceTopic}));
      ws.send(JSON.stringify({id:tradeId,reqType:"sub",dataType:tradeTopic}));}
    catch{retry(token,"订阅请求失败");}
  }};
  ws.onerror=()=>{if(current())retry(token,"网络或 WebSocket 错误");};
  ws.onclose=event=>{if(current())retry(token,"WebSocket 已关闭（"+(Number.isInteger(event.code)?event.code:"未知") +"）");};
  ws.onmessage=async({data})=>{
    try{
      if(!current())return;
      const message=await decode(data);
      if(!current()||!message)return;
      if(message==="Ping"){
        ws.send("Pong");
        if(confirmed.size)arm(TRANSPORT_TIMEOUT);
        return;
      }
      const envelope=JSON.parse(message);
      if([lastId,tradeId].includes(envelope?.id) && envelope.code===0 && !envelope.data){
        confirmed.add(envelope.id===tradeId?tradeTopic:publicPriceTopic);
        arm(TRANSPORT_TIMEOUT);
        if(!latest)label.textContent="已连接，等待新鲜报价。";
        return;
      }
      if(!confirmed.has(envelope?.dataType))return;
      const now=Date.now();
      const trade=envelope.dataType===tradeTopic;
      const tick=trade?parseTradeFrame(message,now):parsePublicTick(message,now);
      if(tick&&tick.time<=now&&now-tick.time<=15000)arm(TRANSPORT_TIMEOUT);
      acceptTick(tick,trade?"逐笔成交":"最新价推送",now);
    }catch{/* a bad frame cannot refresh freshness */}
  };
}
function retry(token,reason){
  if(!active||token!==generation)return;
  generation++;lastTradeAt=0;lastTradeStamp=0;clearTimeout(watchdog);
  if(socket){const old=socket;socket=undefined;try{old.close()}catch{}}
  clear(reason+"，报价已隐藏。准备重连。");
  if(retries>=3){stop();label.textContent="实时连接未恢复："+reason+"。请稍后重试。";return;}
  const delay=2000*(2**retries++);reconnect=setTimeout(start,delay);
}
button.addEventListener("click",()=>{
  if(active){stop();return;}
  active=true;retries=0;button.textContent="停止实时跳价";
  ticker=setInterval(()=>{
    if(latest&&Date.now()-latest.time>15000)clear("实时报价过期，已隐藏；正在等待新报价。");
  },500);
  start();
});
