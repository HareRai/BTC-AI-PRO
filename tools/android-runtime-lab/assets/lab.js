"use strict";
const closed = document.querySelector("#closed-feed");
const strategy = document.querySelector("#strategy-observation");
let activeFeed, expiry, pythonRuntime;
window.beginClosedFeed = id => {
  clearTimeout(expiry);
  activeFeed = {id, periods:Object.create(null),failures:Object.create(null)};
  closed.textContent="正在等待两次行情观察…";
  strategy.textContent="正在评估，不生成策略单。";
};
window.cancelClosedFeed = () => {
  clearTimeout(expiry);
  activeFeed=undefined;
  closed.textContent="尚未读取或结果已失效。";
  strategy.textContent="观望：尚未读取或已失效。";
};
window.pushClosedFeed = (id,period,packet,failure) => {
  if (activeFeed?.id!==id || !["1m","5m","15m","30m","1h","4h","1d","1w"].includes(period)) return;
  try { activeFeed.periods[period]=JSON.parse(packet); } catch { activeFeed.periods[period]=[]; }
  if(typeof failure==="string")activeFeed.failures[period]=failure;
};
window.beginIndependentHistory = id => {
  window.beginClosedFeed(id);
  if(activeFeed?.id!==id) return;
  activeFeed.independent=true;
  closed.textContent="独立历史核验：等待八周期双次REST读取；不连接实时行情。";
  strategy.textContent="未评估策略，不发布策略单。";
};
window.finishClosedFeed = (id,at,recoveryText) => finishFeed(id,at,recoveryText,false);
window.finishIndependentHistory = (id,at,historyText) => finishFeed(id,at,historyText,true);
function finishFeed(id,at,proofText,independent) {
  if (activeFeed?.id!==id || Boolean(activeFeed.independent)!==independent) return;
  const frozen=independent||proofText!==undefined;
  if (!pythonRuntime) { closed.textContent="本地引擎尚未就绪，请稍后重试。"; return; }
  let feedSet=false;
  try {
    const payload={at,periods:activeFeed.periods,failures:activeFeed.failures};
    if(independent){
      if(typeof proofText!=="string")throw Error("missing independent history proof");
      payload.history=JSON.parse(proofText);
    }else if(proofText!==undefined)payload.recovery=JSON.parse(proofText);
    pythonRuntime.globals.set("_feed_text",JSON.stringify(payload));feedSet=true;
    const result=JSON.parse(pythonRuntime.runPython(
      "json.dumps(analyze(json.loads(_feed_text)),ensure_ascii=False,allow_nan=False)"
    ));
    if (result.publish !== false || result.source !== "BingX REST" || result.expires <= Date.now())
      throw Error("freshness or source");
    if(!independent && frozen && (result.recovery?.confirmed!==true || result.recovery?.live_ready!==false
       || result.recovery?.publish!==false || result.recovery.affected_open!==payload.recovery.open))
      throw Error("closed recovery unconfirmed");
    if(independent && (result.history?.confirmed!==true || result.history?.live_ready!==false
       || result.history?.publish!==false || result.as_of!==at || result.recovery!==undefined))
      throw Error("independent history unconfirmed");
    if(frozen){
      // Independent frozen archive only. Require every period and do not show
      // strategy candidates, reuse a WS value, or claim a fresh live result.
      const keys=["1m","5m","15m","30m","1h","4h","1d","1w"];
      if(!result.periods||Object.keys(result.periods).length!==8||!keys.every(k=>{
        const r=result.periods[k];
        return r?.ready===true&&Number.isSafeInteger(r.size)&&r.size>=200&&r.size<=500
          &&Number.isSafeInteger(r.close_time)&&r.close_time<=result.as_of&&[-1,0,1].includes(r.trend);
      })||result.strategy!=="未开放")throw Error("incomplete frozen history");
      closed.textContent=(independent?"独立历史核验通过（八周期双读；未进行实时准入）":"独立历史复核通过（受影响1m已收盘双读；实时准入仍未通过）")+"\n本次冻结快照，非实时 · "
        +new Date(result.as_of).toLocaleTimeString("zh-CN")+"\n"+keys.map(k=>{
          const r=result.periods[k];return k+"："+(r.trend===1?"偏多":r.trend===-1?"偏空":"中性")+" · "+r.size+" 根已收盘K线";
        }).join("\n")+(independent?"\n八周期独立双读；未使用WS行情或风控输入。":"\n八周期独立双读；未使用被拒绝WS行情值。");
      strategy.textContent=independent?"未进行实时准入，未评估策略，未开放策略单。":"观望：实时行情仍阻断，未评估策略，未开放策略单。";
      return;
    }
    const line = ([period, row]) => {
      if (!row.ready) return `${period}：不可用 · ${row.reason}`;
      const d = row.trend === 1 ? "偏多" : row.trend === -1 ? "偏空" : "中性";
      return `${period}：${d} · ${row.size} 根收盘 K 线`;
    };
    closed.textContent="BingX 公开收盘 K 线 · "+new Date(result.as_of).toLocaleTimeString("zh-CN")+
      "\n"+Object.entries(result.periods).map(line).join("\n")+"\n仅分析，策略发布未开放。";
    if (!Array.isArray(result.assessment) || result.assessment.length !== 6) throw Error("incomplete assessment");
    const failed = Object.entries(result.periods).filter(([,row])=>!row.ready);
    const root = result.gate ? "收盘观察："+result.gate+
      (failed.length?"\n不可用周期："+failed.map(([key,row])=>key+" · "+row.reason).join("；"):"")
      :"仅收盘条件评估，未验证实时风控与个人风险配置。";
    const details = result.assessment.map(x => x.name+"："+
      (result.gate&&x.sides.every(side=>side.state==="未评估")?"多空均未评估（全局阻断）":
       x.sides.map(side=>(side.side===1?"多":"空")+" · "+side.state+" / "+side.reason).join("；")));
    strategy.textContent="观望：未开放策略单。\n"+root+"\n"+details.join("\n");
    expiry=setTimeout(window.cancelClosedFeed, Math.max(0,result.expires-Date.now()));
  } catch {
    closed.textContent=independent?"独立历史核验未通过；不显示部分结果，未开放策略。":frozen?"独立历史复核未通过；实时准入仍阻断。":"收盘边界变化或校验失败，未显示结果。";
    strategy.textContent="观望：行情校验失败。";
  } finally {
    try{if(feedSet)pythonRuntime.globals.delete("_feed_text");}finally{activeFeed=undefined;}
  }
}

const status = document.querySelector("#status"), button = document.querySelector("#run");

async function get(name) {
  const r = await fetch(name, {redirect:"error", credentials:"omit"});
  if (!r.ok) throw Error("bundled resource unavailable");
  return r;
}

async function boot() {
  const [python, source, test, live] = await Promise.all([
    loadPyodide({indexURL: new URL("./", location.href).href}),
    (await get("source-subset.json")).json(),
    (await get("lab.py")).text(),
    (await get("closed_feed.py")).text(),
  ]);
  for (const [path, text] of Object.entries(source)) {
    if (!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(path)) throw Error("invalid module path");
    python.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
    python.FS.writeFile(path,text);
  }
  python.runPython(test+"\n"+live);
  pythonRuntime=python;
  status.textContent = "已加载。关闭网络后也能运行这一项自检。";
  button.disabled = false;
  button.addEventListener("click", () => {
    button.disabled = true;
    status.textContent = "正在运行……";
    // Give the UI a chance to show the pending state before running Python.
    setTimeout(() => {
      try {
        const [normal, stale] = JSON.parse(python.runPython("json.dumps([run(False), run(True)])"));
        const ready = Object.entries(normal.frames).filter(([, ok]) => ok).map(([name]) => name);
        if (ready.length !== 8 || stale.frames["1m"] || !stale.gate) throw Error("self-check failed");
        status.textContent = "自检通过\n八周期："+ready.join(" / ")+"\n缺失最新 1m 收盘 K 线：已阻断策略。";
      } catch {
        status.textContent = "自检失败，未开放任何策略功能。";
      } finally {
        button.disabled = false;
      }
    }, 20);
  });
}
boot().catch(() => { status.textContent = "本地引擎没有加载成功，未开放任何策略功能。"; });
