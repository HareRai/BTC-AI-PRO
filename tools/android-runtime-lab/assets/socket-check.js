import {publicPriceSocketUrl,publicPriceTopic,parsePublicTick} from "./publicMarketSocket.js";
const label=document.querySelector("#stream-price"), button=document.querySelector("#stream-button");
const LIMIT=8192;
let active=false, socket, latest, watchdog, ticker, reconnect, retries=0, generation=0;
function clear(message){
  latest=undefined; label.textContent=message;
}
function stop(){
  active=false; generation++;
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
  catch{retry(token);return;}
  const current=()=>active&&token===generation&&socket===ws;
  const arm=()=>{clearTimeout(watchdog);watchdog=setTimeout(()=>{if(current())retry(token)},8000);};
  arm();
  ws.onopen=()=>{if(current()){try{ws.send(JSON.stringify({id:"btc-price-display",reqType:"sub",dataType:publicPriceTopic}));}catch{retry(token);}}};
  ws.onerror=ws.onclose=()=>{if(current())retry(token);};
  ws.onmessage=async({data})=>{
    try{
      if(!current())return;
      const message=await decode(data);
      if(!current()||!message)return;
      if(message==="Ping"){ws.send("Pong");return;}
      const now=Date.now(), tick=parsePublicTick(message,now);
      if(!tick||tick.time>now||(latest&&tick.time<=latest.time))return;
      latest=tick;retries=0;arm();
      label.textContent="BingX WebSocket 实时报价："+tick.price+" USDT  ·  仅显示，不用于策略发布";
    }catch{/* a bad frame cannot refresh freshness */}
  };
}
function retry(token){
  if(!active||token!==generation)return;
  generation++;clearTimeout(watchdog);
  if(socket){const old=socket;socket=undefined;try{old.close()}catch{}}
  clear("实时连接中断，报价已隐藏。");
  if(retries>=3){stop();label.textContent="实时连接未恢复，请稍后重试。";return;}
  const delay=2000*(2**retries++);reconnect=setTimeout(start,delay);
}
button.addEventListener("click",()=>{
  if(active){stop();return;}
  active=true;retries=0;button.textContent="停止实时跳价";
  ticker=setInterval(()=>{
    if(latest&&Date.now()-latest.time>15000)clear("实时报价过期，已隐藏。");
  },500);
  start();
});
