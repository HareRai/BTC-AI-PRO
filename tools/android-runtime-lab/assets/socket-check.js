import {publicPriceSocketUrl,publicPriceTopic,parsePublicTick} from "./publicMarketSocket.js";
const label=document.querySelector("#stream-price"), button=document.querySelector("#stream-button");
const LIMIT=8192;
let active=false, socket, latest, watchdog, ticker, reconnect, retries=0, generation=0, lastStamp=0;
const OPEN_TIMEOUT=12000, TRANSPORT_TIMEOUT=25000;
function clear(message){
  latest=undefined; label.textContent=message;
}
function stop(){
  active=false; generation++; lastStamp=0;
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
function start(){
  if(!active)return;
  const token=++generation;
  label.textContent="连接 BingX 公共 WebSocket…";
  let ws;
  try{ws=new WebSocket(publicPriceSocketUrl);socket=ws;ws.binaryType="arraybuffer";}
  catch{retry(token,"连接建立失败");return;}
  const current=()=>active&&token===generation&&socket===ws;
  let acknowledged=false;
  // The connection watchdog tracks recognized traffic. It cannot make a
  // missing or stale quote fresh. Quote expiry has a separate 15s timer.
  const arm=delay=>{clearTimeout(watchdog);watchdog=setTimeout(()=>{
    if(current())retry(token,acknowledged?"心跳或有效消息超时":"连接或订阅确认超时");
  },delay);};
  arm(OPEN_TIMEOUT);
  ws.onopen=()=>{if(current()){
    label.textContent="正在确认行情订阅…";
    arm(OPEN_TIMEOUT);
    try{ws.send(JSON.stringify({id:"btc-price-display",reqType:"sub",dataType:publicPriceTopic}));}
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
        if(acknowledged)arm(TRANSPORT_TIMEOUT);
        return;
      }
      const envelope=JSON.parse(message);
      if(envelope?.id==="btc-price-display" && envelope.code===0 && !envelope.data){
        if(!acknowledged){
          acknowledged=true;arm(TRANSPORT_TIMEOUT);
          label.textContent="已连接，等待新鲜报价。";
        }
        return;
      }
      if(!acknowledged)return;
      const now=Date.now(), tick=parsePublicTick(message,now);
      if(!tick||tick.time>now||tick.time<=lastStamp)return;
      lastStamp=tick.time;latest=tick;retries=0;arm(TRANSPORT_TIMEOUT);
      label.textContent="BingX WebSocket 实时报价："+tick.price+" USDT  ·  仅显示，不用于策略发布";
    }catch{/* a bad frame cannot refresh freshness */}
  };
}
function retry(token,reason){
  if(!active||token!==generation)return;
  generation++;clearTimeout(watchdog);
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
