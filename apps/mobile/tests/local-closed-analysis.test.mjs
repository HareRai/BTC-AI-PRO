import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
test("local candidate mounts only while open and foreground, without a second live ticker", () => {
  const screen=read("../app/analysis.tsx"), component=read("../src/LocalClosedAnalysis.tsx");
  assert.match(screen,/direct && <LocalClosedAnalysis/);
  assert.match(component,/opened && focused && active/);
  assert.match(component,/s !== "active".*setOpened\(false\)/);
  assert.match(component,/setFocused\(false\); setOpened\(false\)/);
  assert.match(component,/requireOptionalNativeModule/);
  assert.doesNotMatch(component,/openPublicPrice|marketSocket|new WebSocket/);
  assert.match(component,/尚未开放真实策略单/);
  const prepare=read("../scripts/prepare-local-analysis.sh");
  assert.match(prepare,/connect-src 'self';/);
  assert.doesNotMatch(prepare,/socket-check\.js|wss:\/\//);
});
test("native observer uses bounded public reader and has no publication or JavaScript bridge", () => {
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), reader=read(base+"ClosedBarReader.java"), policy=read(base+"ClosedPairPolicy.java");
  assert.match(pane,/OWNER.compareAndSet\(false,true\)/);
  assert.match(pane,/OWNER.set\(false\)/);
  assert.match(pane,/generation\+\+/);
  assert.match(pane,/lastStart < 60000/);
  assert.match(policy,/REQUEST_GAP_MS=3500L/);
  assert.match(policy,/REQUEST_GAP_MS-\(/);
  assert.match(policy,/"1m".equals\(period\)\?2:1/);
  assert.match(policy,/MIN_RATE_COOLDOWN_MS=300000L/);
  assert.match(pane,/rateLimitedUntil=ClosedPairPolicy\.cooldownUntil\(now,rateLimitedUntil,duration\)/);
  assert.match(pane,/now < rateLimitedUntil/);
  assert.match(pane,/restoreRateLimit\(context\)/);
  assert.match(pane,/Settings\.Global\.BOOT_COUNT/);
  assert.match(pane,/Context\.MODE_PRIVATE/);
  assert.match(pane,/pauseAfterRateLimit\(SystemClock\.elapsedRealtime\(\),read\.cooldownMs\)/);
  assert.match(pane,/pauseAfterRateLimit\(SystemClock\.elapsedRealtime\(\),input\.cooldownMs\)/);
  assert.match(reader,/getHeaderField\("Retry-After"\)/);
  assert.match(read(base+"PublicRiskReader.java"),/getHeaderField\("Retry-After"\)/);
  assert.match(pane,/PUBLIC_QUOTA.remaining\(clickedAt\)/);
  for (const source of [reader,read(base+"PublicRiskReader.java")]) {
    assert.match(source,/PUBLIC_QUOTA.requireReady/);
    assert.match(source,/X-RateLimit-Requests-Remain/);
    assert.match(source,/X-RateLimit-Requests-Expire/);
    assert.match(source,/PUBLIC_QUOTA.observeSuccess/);
  }
  const transport=read(base+"PublicObservationSocket.java"),buffer=read(base+"LiveFrameBuffer.java");
  assert.match(pane,/observer.awaitFreshCapture\(observer.currentSession\(\),minuteEnd,/);
  assert.match(transport,/SystemClock.elapsedRealtime\(\)\+3000L/);
  assert.match(transport,/result.elapsed<deadline/);
  assert.match(transport,/formingVolumeStop.observe\(period,/);
  assert.match(transport,/if\(formingVolumeStop.failure\(\)!=null\)\{[\s\S]*?close\(\);\s*if\(volumeStopListener!=null\)volumeStopListener.accept\(formingVolumeStop.regression\(\)\);\s*return;/);
  assert.match(transport,/acknowledgements.contains\(\(String\)obj.opt\("dataType"\)\)/);
  assert.match(transport,/String early=formingVolumeStop.failure\(\)/);
  assert.match(read(base+"FormingVolumeStop.java"),/v.compareTo\(old.volume\)<0/);
  assert.match(buffer,/tradeTime<=wall&&wall-tradeTime<=10000L/);
  assert.match(buffer,/wall-minuteEnd>=59900L/);
  const beforeRead=pane.indexOf("String prefix=checkInitialFrames");
  const sampler=pane.indexOf("sampler=new ClosedPairPolicy",beforeRead);
  assert.ok(beforeRead>0&&sampler>beforeRead);
  assert.match(pane.slice(beforeRead,sampler),/if\(!\("继续读取"\.equals\(prefix\)\|\|conditionalCollection\)\|\|!observer\.readyForReads\(\)\|\|id!=generation\)\{[\s\S]*?return;/);
  assert.match(pane.slice(beforeRead,sampler),/boolean conditionalCollection=bracketMode&&referenceEvidence!=null&&"条件校时继续读取".equals\(prefix\)/);
  assert.match(pane,/window\.livePrefixReceipt/);
  assert.match(pane,/初始前检（未读 REST）/);
  assert.match(pane,/完整采集复核/);
  assert.match(pane,/读取尝试/);
  assert.match(pane,/getWindowVisibility\(\)!=VISIBLE/);
  assert.match(pane,/setAllowFileAccess\(false\)/);
  assert.doesNotMatch(pane,/addJavascriptInterface|WebSocket|publishPlan/);
  assert.match(reader,/quote\/klines\?symbol=BTC-USDT/);
  assert.match(reader,/setInstanceFollowRedirects\(false\)/);
});

test("local two-stage candidate is a single-use private rollback payload, never DOM strategy", async () => {
  const {runInNewContext}=await import("node:vm");
  const panel={textContent:""},risk={textContent:""};
  let worker;
  class FakeWorker {
    constructor(){worker=this;}
    postMessage(data){this.last=data;}
    terminate(){this.terminated=true;}
  }
  const activeFeed={id:7,periods:{}};
  const window={beginClosedFeed(){},cancelClosedFeed(){}};
  const ctx={window,document:{querySelector:x=>x==="#live-diagnostic"?panel:risk},
    Worker:FakeWorker,Date:{now:()=>1796083237000},Uint8Array,atob,TextDecoder,JSON,Number,Set,Math,String,
    clearTimeout:()=>{},setTimeout:()=>0,activeFeed,
    pythonRuntime:{globals:{set(){},delete(){}},runPython:()=>JSON.stringify({publish:false,ready:true,
      reason:"synthetic",subscriptions:9,periods:8,frames:2})}};
  runInNewContext(read("../../../tools/runtime-risk-proof/live-pane.js"),ctx);
  window.beginClosedFeed(7);
  window.beginLiveEvidence(7,JSON.stringify({capital:"simulated"}),true);
  assert.equal(worker.last.mode,"warm");
  const packet=Buffer.from(JSON.stringify({wall:1796083237000})).toString("base64");
  window.pushLiveEvidenceChunk(7,0,1,packet);
  window.finishLiveEvidence(7);
  assert.equal(worker.last.mode,"prepare");
  worker.onmessage({data:{id:7,stage:"prepared",state:"等待第二次实时核验",publish:false}});
  assert.equal(window.liveHandshakeState(7),"prepared");
  window.beginLiveFinalize(7);
  window.pushLiveFinalizeChunk(7,0,1,packet);
  window.finishLiveFinalize(7);
  assert.equal(worker.last.mode,"finalize");
  worker.onmessage({data:{id:7,stage:"done",state:"候选通过二次独立校验",publish:false,
    rehearsal:{ticket:{marker:"PRIVATE_SYNTHETIC_TEST_ONLY"},limits:{budget:"1"},quote:{},at:1796083237000}}});
  assert.equal(window.liveHandshakeState(7),"done");
  assert.doesNotMatch(panel.textContent+risk.textContent,/PRIVATE_SYNTHETIC_TEST_ONLY/);
  assert.match(window.takePrivateRehearsal(7),/PRIVATE_SYNTHETIC_TEST_ONLY/);
  assert.equal(window.takePrivateRehearsal(7),null);
  window.finishNativeRehearsal(7,"私有事务回滚演练通过");
  assert.match(risk.textContent,/未发布真实策略/);
  assert.ok(worker.terminated);
  const pane=read("../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/ClosedAnalysisPane.java");
  assert.match(pane,/journal\.rehearseAfterIndependentValidation/);
  assert.doesNotMatch(pane,/journal\.storeAfterIndependentValidation|addJavascriptInterface/);
});

test("native storage self-test uses a pinned synthetic fixture and isolated DB only",()=>{
  const root="../../../tools/runtime-risk-proof/";
  const raw=read(root+"fixtures/native-journal-synthetic.json");
  const fixture=JSON.parse(raw);
  assert.equal(fixture.kind,"SYNTHETIC_TEST_ONLY_NEVER_TRADE");
  assert.equal(fixture.cases.length,12);
  assert.ok(fixture.cases.every(x=>x.label.startsWith("synthetic-")&&x.ticket.symbol==="BTC-USDT"));
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const journal=read(base+"LocalStrategyJournal.java"),self=read(base+"NativeJournalSelfTest.java"),pane=read(base+"ClosedAnalysisPane.java");
  assert.match(journal,/if\(!testOnly\)throw new IllegalStateException\("synthetic commit forbidden in real journal"\)/);
  assert.match(journal,/throw new IllegalStateException\("real publication is disabled in this preview"\)/);
  assert.match(self,/app\.deleteDatabase\(name\)/);
  assert.match(self,/rehearseAfterIndependentValidation/);
  assert.match(self,/fixture hash/);
  assert.match(pane,/NativeJournalSelfTest\.run\(getContext\(\)\)/);
  assert.doesNotMatch(pane,/synthetic-journal-fixtures\.json/); // never web-exposed
});

test("native report header is bound to the terminal live run, not generic closed-feed success",()=>{
  const pane=read("../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/ClosedAnalysisPane.java");
  const prepare=read("../scripts/prepare-local-analysis.sh");
  assert.match(pane,/requestDisallowInterceptTouchEvent\(true\)/);
  assert.match(pane,/requestDisallowInterceptTouchEvent\(false\)/);
  assert.match(pane,/if\(id!=generation\|\|run!=job\|\|web==null\|\|getWindowVisibility\(\)!=VISIBLE\)return/);
  assert.match(pane,/window.liveDiagnosticReceipt/);
  assert.match(pane,/历史采集，不发布/);
  assert.match(pane,/未验证通过/);
  assert.match(pane,/if\(live\)\{\s*if\(bracketMode\)showLiveReceipt[\s\S]*?else showLiveReceipt/);
  assert.match(pane,/else if\(independentHistory\)\{[\s\S]*?window.finishIndependentHistory/);
  assert.ok(prepare.indexOf('id="live-diagnostic"')<prepare.indexOf('id="strategy-observation"'));
});

test("one-shot recovery is foreground-only and restarts the complete evidence flow",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), plan=read(base+"LiveRecoveryWindow.java");
  assert.match(plan,/QUIET_MS=300000L/);
  assert.match(plan,/alreadyRetried\|\|privateProfile\|\|!knownVolumeCause\|\|captured/);
  assert.match(plan,/if\(consumed\)return false;\s*consumed=true/);
  assert.match(plan,/active&&now>=notBefore&&now<=notBefore\+WAKE_WINDOW_MS&&rateWait==0L&&quotaWait==0L/);
  assert.match(pane,/generation\+\+;cancelPendingRecovery\(\);cancelClockProbe\(\);closeLive\(\)/);
  assert.match(pane,/if\(pendingRecovery!=plan\)return/);
  assert.match(pane,/id==generation&&run==job&&ready&&web!=null&&getWindowVisibility\(\)==VISIBLE&&isAttachedToWindow\(\)&&riskDraft.isEmpty\(\)/);
  assert.match(pane,/plan.take\(now,active&&lastAcquisitionStart\(\)==expectedStart&&\(!plan.historicalOnly\(\)\|\|plan.historyWallAllowed\(System.currentTimeMillis\(\)\)\),rateWait\(now\),ClosedPairPolicy.PUBLIC_QUOTA.remaining\(now\)\)/);
  assert.match(pane,/if\(!retry\)\{[\s\S]*?return;[\s\S]*?poll\(!plan.historicalOnly\(\),plan\)/);
  assert.match(pane,/volumeCause=observer.volumeRegression\(\)/);
  assert.match(pane,/ClosedPairPolicy.Reason publicRiskFailure=null/);
  assert.match(pane,/if\(input.reason!=null\)\{\s*publicRiskFailure=input.reason;/);
  // Continuous transport may only replace its generic disconnect reason;
  // explicit REST, quota or worker failures remain the original reason.
  assert.match(pane,/timing!=null&&\(\(rollingMode&&"连接中断或前台会话已停止".equals\(liveReason\)\)\|\|LiveRecoveryWindow.shouldPreferTransportFailure\(liveReason,\s*livePacket!=null,publicRiskFailure\)/);
  assert.match(plan,/if\(publicRiskFailure!=null\)return publicRiskFailure==ClosedPairPolicy.Reason.CANCELLED/);
  assert.match(pane,/rateWait\(finishedElapsed\)==0L&&ClosedPairPolicy.PUBLIC_QUOTA.remaining\(finishedElapsed\)==0L/);
  assert.match(pane,/LiveRecoveryWindow.planForMode\(bracketMode,previous!=null,!selectedRisk.isEmpty\(\),\s*volumeCause,captured!=null/);
  assert.match(pane,/new PublicObservationSocket\(\)/);
  assert.match(pane,/sampler=new ClosedPairPolicy\(clock,start\+ClosedPairPolicy.LIVE_BUDGET_MS\)/);
  assert.match(pane,/final int id=generation, run=\+\+job/);
  assert.match(pane,/window.beginClosedFeed\?\.\("\+run/);
  assert.match(pane,/window.beginLiveEvidence\?\.\("\+run/);
  assert.match(pane,/取消自动复核/);
  assert.match(pane,/previous.firstFailure/);
  assert.match(pane,/if\(planned!=null&&pendingRecovery!=planned\)return/);
  assert.doesNotMatch(pane,/journal\.storeAfterIndependentValidation/);
});

test("new diagnostic run clears old WebView evidence and rejects delayed old callbacks",async()=>{
  const {runInNewContext}=await import("node:vm");
  const panel={textContent:""},risk={textContent:""};
  const calls=[],globals=new Map();
  const ctx={window:{
      beginClosedFeed(id){ctx.activeFeed={id,periods:{}}},
      cancelClosedFeed(){ctx.activeFeed=undefined}
    },document:{querySelector:x=>x==="#live-diagnostic"?panel:risk},
    Date:{now:()=>1800000000000},Uint8Array,atob,TextDecoder,JSON,Number,Set,Math,String,
    clearTimeout:()=>{},setTimeout:()=>0,
    pythonRuntime:{globals:{set(k,v){globals.set(k,v)},delete(k){globals.delete(k)}},runPython:()=>{
      const source=JSON.parse(globals.get("_live_native_text"));
      calls.push(source);
      return JSON.stringify({ready:true,publish:false,reason:"模拟通过",subscriptions:9,periods:8,frames:2});
    }}};
  runInNewContext(read("../../../tools/runtime-risk-proof/live-pane.js"),ctx);
  const w=ctx.window;
  w.beginClosedFeed(7);w.beginLiveEvidence(7);
  ctx.activeFeed.periods={old:"never reuse"};
  // The old run must be terminal and may not be revived by late chunks.
  w.failLiveEvidence(7,"成交量倒退");
  assert.match(w.liveDiagnosticReceipt(7),/成交量倒退/);
  assert.equal(ctx.activeFeed,undefined);
  w.beginClosedFeed(8);w.beginLiveEvidence(8);
  assert.equal(w.liveDiagnosticReceipt(7),null);
  assert.deepEqual(ctx.activeFeed.periods,{});
  ctx.activeFeed.periods={fresh:"new session only"};
  const packet=Buffer.from(JSON.stringify({wall:1800000000000,session:1})).toString("base64");
  w.failLiveEvidence(7,"late failure");
  w.pushLiveEvidenceChunk(7,0,1,packet);w.finishLiveEvidence(7);
  assert.equal(calls.length,0);
  assert.equal(w.liveDiagnosticReceipt(8),null);
  w.pushLiveEvidenceChunk(8,0,1,packet);w.finishLiveEvidence(8);
  assert.equal(calls.length,1);
  assert.deepEqual(calls[0].periods,{fresh:"new session only"});
  assert.match(w.liveDiagnosticReceipt(8),/采集时准入通过.*模拟通过/);
  w.finishLiveEvidence(7);
  assert.equal(calls.length,1);
  assert.equal(w.liveDiagnosticReceipt(7),null);
});


test("volume failure receipt comes from bounded native fields, survives one-shot UI, never reaches the strategy bridge",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const guard=read(base+"FormingVolumeStop.java"), socket=read(base+"PublicObservationSocket.java"), plan=read(base+"LiveRecoveryWindow.java"), pane=read(base+"ClosedAnalysisPane.java");
  assert.match(guard,/regression=new Regression\(period,old,current\);/);
  assert.match(guard,/if\(failure!=null\|\|period==null\)return/);
  assert.match(guard,/previous.volume.toString\(\)/);
  assert.match(guard,/current.volume.toString\(\)/);
  assert.match(socket,/synchronized FormingVolumeStop.Regression volumeRegressionReceipt\(\)\{return formingVolumeStop.regression\(\);\}/);
  assert.match(pane,/observer.close\(\);\s*String timing=observer.timingFailure\(\)/);
  assert.match(pane,/final FormingVolumeStop.Regression regression=observer==null\?null:observer.volumeRegressionReceipt\(\)/);
  assert.match(plan,/final FormingVolumeStop.Regression firstRegression/);
  assert.match(pane,/String diagnostic=pendingRecovery.firstDiagnostic\(\);\s*cancelPendingRecovery/);
  assert.match(pane,/previous==null\?"":previous.firstDiagnostic\(\)/);
  assert.match(pane,/regression==null\?"":.*regression.receipt\(\)/);
  assert.match(pane,/status.setText\(\(planned!=null[\s\S]*?\+diagnostic\);\s*web.evaluateJavascript/);
  assert.match(pane,/String terminal=[^\n]*\+receipt\+extra\+diagnostic\+"\\n"\+restTiming;\s*status.setText\(terminal\);/);
  assert.doesNotMatch(pane,/JSONObject.quote\((?:diagnostic|regression|previous.firstDiagnostic|plan.firstDiagnostic)/);
  assert.doesNotMatch(pane,/put\("(?:diagnostic|regression|firstRegression)"/);
});

test("quote hint and immutable evidence snapshot use the same socket record lock",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const observer=read(base+"PublicObservationSocket.java"), buffer=read(base+"LiveFrameBuffer.java");
  assert.match(observer,/private synchronized void record\(WebSocket ws,String raw\)/);
  assert.match(observer,/private synchronized LiveFrameBuffer.Snapshot freshSnapshot\(/);
  assert.match(observer,/long wall=System.currentTimeMillis\(\),elapsed=SystemClock.elapsedRealtime\(\);\s*if\(LiveFrameBuffer.freshWaitSlice\(wall,elapsed,deadline,minuteEnd\)<=0\)return null;\s*return buffer.snapshotIfFresh\(expected,wall,elapsed,latestTradeHint\)/);
  assert.match(observer,/LiveFrameBuffer.Snapshot fresh=freshSnapshot\(expected,minuteEnd,until\);\s*if\(fresh!=null\)return active.getAsBoolean\(\)&&fresh.elapsed<deadline\?fresh:null/);
  assert.doesNotMatch(observer,/if\(LiveFrameBuffer.freshTradeHint\(wall,latestTradeHint\)\)break/);
  assert.match(observer,/dualRolling&&dual&&!extra&&elapsed>=until/);
  assert.match(observer,/extra=true;until=next/);
  assert.match(buffer,/if\(tradeTime<=wall\|\|tradeTime-wall>5000L\)return elapsed/);
  assert.match(buffer,/Math.min\(deadline-15000L,elapsed\+3000L\)/);
  assert.match(buffer,/Math.min\(slice,tradeTime-wall\)/);
  assert.match(buffer,/if\(!freshTradeHint\(wall,tradeTime\)\)return null;\s*return snapshot\(id,wall,elapsed\)/);
  assert.match(buffer,/tradeTime>0&&tradeTime<=wall&&wall-tradeTime<=10000L/);
  // No bypass: a bounded diagnostic fallback still returns raw evidence to
  // the strict independent replay rather than claiming the hint is admission.
  assert.match(observer,/LiveFrameBuffer.Snapshot result=snapshot\(expected\);\s*return result!=null&&result.elapsed<deadline\?result:null/);
});

test("1m automatic recovery has a separate historical-only lane and original strategy remains blocked",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), plan=read(base+"LiveRecoveryWindow.java");
  const lab=read("../../../tools/android-runtime-lab/assets/lab.js"), py=read("../../../tools/android-runtime-lab/assets/closed_feed.py"), live=read("../../../tools/runtime-risk-proof/live-pane.js");
  assert.match(plan,/firstRegression!=null&&firstRegression.affectedMinuteOpen\(\)>0L/);
  assert.match(plan,/wall-received>=QUIET_MS/);
  assert.match(pane,/poll\(!plan.historicalOnly\(\),plan\)/);
  assert.match(pane,/historicalRecovery=previous!=null&&previous.historicalOnly\(\)&&independentHistory/);
  assert.match(pane,/if\(historicalRecovery\)send\("window.markClosedRecovery/);
  assert.match(pane,/if\(historicalRecovery&&\(!selectedRisk.isEmpty\(\)\|\|!previous.historyWallAllowed\(recoveryStartWall\)\)\)return/);
  assert.match(pane,/if\(live\)\{\s*markAcquisitionStart\(start\)/);
  assert.match(pane,/仅进行|实时准入仍未通过/);
  assert.match(live,/window.markClosedRecovery=id=>\{\s*if\(activeFeed\?\.id!==id\)return;\s*livePanel.textContent="实时准入未通过/);
  assert.match(lab,/if\(proofText!==undefined\)payload.recovery=JSON.parse\(proofText\)/);
  assert.match(lab,/result.recovery\?\.confirmed!==true \|\| result.recovery\?\.live_ready!==false/);
  assert.match(lab,/独立历史复核通过（受影响1m已收盘双读；实时准入仍未通过）/);
  assert.match(py,/verify_closed_recovery\(payload\["recovery"\], pairs, records, at\)/);
  assert.match(py,/"confirmed": True, "live_ready": False, "publish": False/);
});

test("history renderer cannot turn partial recovery or tampered output into live readiness",async()=>{
  const {runInNewContext}=await import("node:vm");
  const closed={textContent:""},strategy={textContent:""},live={textContent:""},risk={textContent:""};
  const panels={"#closed-feed":closed,"#strategy-observation":strategy,"#live-diagnostic":live,"#risk-shadow":risk};
  const globals=new Map(),payloads=[];
  let response={publish:false,source:"BingX REST",expires:1800000060000,as_of:1800000000000,
    periods:Object.fromEntries(["1m","5m","15m","30m","1h","4h","1d","1w"].map(k=>[k,{ready:true,trend:1,size:499,close_time:1799999940000}])),gate:null,strategy:"未开放",
    assessment:Array.from({length:6},(_,i)=>({name:"策略"+i,sides:[{side:1,state:"拒绝",reason:"模拟"}]})),
    recovery:{confirmed:true,live_ready:false,publish:false,affected_open:1798374960000}};
  const pythonStub={globals:{set:(k,v)=>globals.set(k,v),delete:k=>globals.delete(k)},runPython:()=>{
    payloads.push(JSON.parse(globals.get("_feed_text")));return JSON.stringify(response);
  }};
  const ctx={window:{},document:{querySelector:k=>panels[k]},clearTimeout:()=>{},setTimeout:()=>0,
    Date:class extends Date {static now(){return 1800000000000}},JSON,Number,Set,Math,String,Uint8Array,atob,TextDecoder,pythonStub};
  const src=read("../../../tools/android-runtime-lab/assets/lab.js").split("const status = document.querySelector")[0];
  runInNewContext(src+"\npythonRuntime=pythonStub;",ctx);
  runInNewContext(read("../../../tools/runtime-risk-proof/live-pane.js"),ctx);
  const w=ctx.window,meta=JSON.stringify({open:1798374960000,priorReceipt:1798374979726,start:1800000000000});
  w.beginClosedFeed(1);w.markClosedRecovery(1);
  assert.match(live.textContent,/实时准入未通过/);
  w.pushClosedFeed(1,"1m","[]","");
  w.finishClosedFeed(1,1800000000000,meta);
  assert.match(closed.textContent,/独立历史复核通过.*实时准入仍未通过/);
  assert.match(strategy.textContent,/未开放策略单/);
  assert.equal(payloads[0].recovery.open,1798374960000);
  assert.match(live.textContent,/实时准入未通过/);
  for(const change of [{confirmed:false},{live_ready:true},{publish:true},{affected_open:1}]){
    response.recovery={confirmed:true,live_ready:false,publish:false,affected_open:1798374960000,...change};
    w.beginClosedFeed(2);w.markClosedRecovery(2);w.finishClosedFeed(2,1800000000000,meta);
    assert.match(closed.textContent,/独立历史复核未通过/);
    assert.match(live.textContent,/实时准入未通过/);
  }
  response.recovery={confirmed:true,live_ready:false,publish:false,affected_open:1798374960000};
  const originalPeriods=structuredClone(response.periods);
  for(const mutate of [p=>delete p["5m"],p=>p["1m"].ready=false,p=>p["1d"].close_time=1800000000001,p=>p["1h"].size=199,p=>p["1w"].trend=99]){
    response.periods=structuredClone(originalPeriods);mutate(response.periods);
    w.beginClosedFeed(5);w.markClosedRecovery(5);w.finishClosedFeed(5,1800000000000,meta);
    assert.match(closed.textContent,/独立历史复核未通过/);
  }
  response.periods=originalPeriods;
  w.beginClosedFeed(3);w.markClosedRecovery(3);w.beginClosedFeed(4);
  w.finishClosedFeed(3,1800000000000,meta);
  assert.doesNotMatch(closed.textContent,/复核通过/);
  assert.doesNotMatch(live.textContent,/准入通过/);
});

test("historical recovery waits for actual wall receipts without changing live sampler pacing",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), guard=read(base+"HistoricalReadPacer.java"), sampler=read(base+"ClosedPairPolicy.java");
  assert.match(pane,/independentHistory\s*\?new HistoricalReadPacer\(clock,start\+ClosedPairPolicy.LIVE_BUDGET_MS\):null/);
  assert.match(pane,/historyPacer.beforeRead\(\(\)->id==generation\);\s*JSONObject row=ClosedBarReader.readCandles\(period,end\);\s*if\(historyPacer!=null\)historyPacer.afterRead/);
  assert.match(pane,/if\(reason!=null\)\{liveReason=independentHistory\?period\+" · "\+reason.label:reason.label;return;\}/);
  assert.match(guard,/REQUEST_GAP_MS-\(wall-previousRequested\),1L-\(wall-previousReceived\)/);
  assert.match(guard,/requested-previousRequested<ClosedPairPolicy.REQUEST_GAP_MS\|\|requested<=previousReceived/);
  assert.match(guard,/Math.abs\(\(wall-startWall\)-\(now-startElapsed\)\)>500L/);
  assert.match(sampler,/REQUEST_GAP_MS=3500L/);
});

test("only independent historical 1m uses safe window, original live gate stays strict",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), guard=read(base+"HistoricalReadPacer.java"), sampler=read(base+"ClosedPairPolicy.java");
  assert.match(pane,/independentHistory&&"1m"\.equals\(period\)\s*\?sampler\.readHistoricalMinute\(candleReader,\(\)->id==generation,historyPacer\)\s*:sampler\.read\(period,step,offset/);
  assert.match(sampler,/return readPair\(period,step,offset,reader,active,null\)/);
  assert.match(sampler,/historyMinute==null&&"1m"\.equals\(period\)\?2:1/);
  assert.match(sampler,/if\(page==0&&historyMinute!=null\)\{[\s\S]*?historyMinute\.beforeMinutePair\(active\);[\s\S]*?end=boundary\(clock.wall\(\),step,offset\)/);
  assert.match(guard,/60000L-phase<=24000L\?62000L-phase:0L/);
  assert.match(guard,/deadline-clock.elapsed\(\)<=wait\+22000L/);
  assert.match(pane,/独立历史收盘复核未完成；实时准入仍阻断，不发布策略。.*\+reason/);
});

test("future timestamp diagnosis is a separate bounded display-only activity with original snapshot continuity",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), policy=read(base+"ClockDiagnosticPolicy.java"), reader=read(base+"PublicClockReader.java");
  const method=pane.slice(pane.indexOf("private void beginClockDiagnostic("),pane.indexOf("private String jsResult("));
  assert.match(pane,/captureWall=snapshot.wall;captureElapsed=snapshot.elapsed;/);
  assert.match(pane,/if\(allowPostAux&&ClockDiagnosticPolicy.eligible\(receipt,riskDraft.isEmpty\(\),planned!=null\|\|previous!=null\)\)\s*beginClockDiagnostic\(id,run,terminal,anchorWall,anchorElapsed\)/);
  assert.match(method,/ClockDiagnosticPolicy.continuous\(anchorWall,anchorElapsed,System.currentTimeMillis\(\),now\)/);
  assert.match(method,/rateWait\(now\)>0\|\|ClosedPairPolicy.PUBLIC_QUOTA.remaining\(now\)>0\|\|!claim\(now\)/);
  assert.match(method,/\(\)->clockProbe==probe&&id==generation/);
  assert.match(method,/now\+ClockDiagnosticPolicy.GAP,anchorWall,anchorElapsed/);
  assert.match(method,/pauseAfterRateLimit\(/);
  assert.match(method,/finally\{try\{probe.close\(\);\}catch\(RuntimeException ignored\)\{\}finally\{OWNER.set\(false\);\}\}/);
  assert.match(method,/if\(clockProbe!=probe\|\|id!=generation\|\|run!=job\|\|web==null\|\|getWindowVisibility\(\)!=VISIBLE\|\|!isAttachedToWindow\(\)\)return/);
  assert.match(method,/status.setText\(terminal\+"\\n"\+osNote\+"\\n"\+report\)/);
  assert.doesNotMatch(method,/send\(|evaluateJavascript|publish\(|SystemClock.setCurrentTimeMillis|window\./);
  assert.match(pane,/generation\+\+;cancelPendingRecovery\(\);cancelClockProbe\(\);closeLive\(\)/);
  assert.match(pane,/if\(probe!=null\)\{try\{probe.close\(\);\}/);
  assert.match(pane,/getPackageInfo\(getContext\(\).getPackageName\(\),0\)/);
  assert.match(pane,/p.getLongVersionCode\(\):p.versionCode/);
  assert.match(pane,/SystemClock.currentNetworkTimeClock\(\).millis\(\)/);
  assert.match(policy,/MAX_READS=5/);
  assert.match(policy,/GAP=3500L, BUDGET=30000L, PER_CALL=8000L, MAX_ANCHOR_AGE=45000L/);
  assert.match(policy,/!continuous\(anchorWall,anchorElapsed,sample.send,sample.monoSend\)/);
  assert.match(policy,/!continuous\(anchorWall,anchorElapsed,sample.receive,sample.monoReceive\)/);
  assert.match(reader,/https:\/\/open-api.bingx.com\/openApi\/swap\/v2\/server\/time/);
  assert.match(reader,/followRedirects\(false\).followSslRedirects\(false\)/);
  assert.match(reader,/retryOnConnectionFailure\(false\)/);
  assert.match(reader,/ClosedPairPolicy.PUBLIC_QUOTA.requireReady\(now\)/);
  assert.match(reader,/if\(pending!=null\)pending.cancel\(\)/);
  assert.doesNotMatch(reader,/apiKey|secretKey|Authorization|\/trade\//i);
});

test("REST clock ledger records both real clocks, displays only same-capture evidence and never alters the original gate",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const bar=read(base+"ClosedBarReader.java"),risk=read(base+"PublicRiskReader.java"),pane=read(base+"ClosedAnalysisPane.java"),ledger=read(base+"RestClockLedger.java");
  for(const source of [bar,risk]){
    assert.match(source,/long received\s*=\s*System.currentTimeMillis\(\);\s*long receivedElapsed\s*=\s*SystemClock.elapsedRealtime\(\);/);
    assert.match(source,/\.put\("requested",requested\)\.put\("received",received\)\s*\.put\("requestedElapsed",started\)\.put\("receivedElapsed",receivedElapsed\)/);
    assert.doesNotMatch(source,/SystemClock.setCurrentTimeMillis|ClockEvidence\.Interval|serverTime\s*[+-]/);
  }
  assert.match(pane,/captureStartWall=snapshot.startWall;captureStartElapsed=snapshot.startElapsed;/);
  assert.match(pane,/restTimingEntries.add\(restTimingEntry\(name,input.pages.get\(0\)\)\)/);
  assert.match(pane,/if\(live\)restTimingEntries.add\(restTimingEntry\(period,row\)\)/);
  assert.match(pane,/final String restTiming=RestClockLedger.audit\(captureStartWall,captureStartElapsed,anchorWall,anchorElapsed,attempts,restTimingEntries\).receipt\(\)/);
  assert.match(pane,/receipt\+extra\+diagnostic\+"\\n"\+restTiming/);
  assert.match(pane,/if\(allowPostAux&&ClockDiagnosticPolicy.eligible\(receipt,/);
  assert.match(ledger,/entries.size\(\)!=COUNT\|\|attempts!=COUNT/);
  assert.match(ledger,/m0-prevStart<3500L/);
  assert.match(ledger,/仅时间诊断，不改变实时准入/);
  assert.doesNotMatch(ledger,/okhttp|URL\s*\(|SystemClock\.|publish\(|quote\(|strategy\(|setCurrentTimeMillis/);
});

test("complete time bracket is opt-in, bound to real socket generation and read-only",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), socket=read(base+"PublicObservationSocket.java"),
    bracket=read(base+"CaptureClockBracket.java"), session=read(base+"CaptureBracketSession.java"),
    window=read(base+"BracketWindowPolicy.java"), note=read(base+"BracketMarketClockNote.java");
  assert.match(pane,/else if\(riskDraft.isEmpty\(\)\)poll\(true,null,true\)/);
  assert.match(pane,/private void poll\(boolean live,LiveRecoveryWindow previous\)\{poll\(live,previous,false\);\}/);
  assert.match(pane,/if\(bracketMode&&\(!live\|\|previous!=null\|\|!riskDraft.isEmpty\(\)\)\)return/);
  assert.match(pane,/active=\(\)->id==generation&&bracketProbe==bracketReader/);
  assert.match(pane,/quota=\(\)->rateWait\(clock.elapsed\(\)\)==0L&&ClosedPairPolicy.PUBLIC_QUOTA.remaining\(clock.elapsed\(\)\)==0L/);
  assert.match(pane,/if\(failure.reason==ClosedPairPolicy.Reason.RATE_LIMIT\)pauseAfterRateLimit/);
  assert.match(pane,/BracketWindowPolicy.await\(bracketClock,active,quota\)/);
  assert.match(pane,/!bracket.prepare\(\)\|\|!bracket.awaitCaptureStart\(\)\|\|ClosedPairPolicy.liveWindowDelay\(clock.wall\(\)\)!=0L/);
  assert.match(pane,/bracketSession=observer.currentSession\(\);\s*if\(!bracket.captureStarted\(observer.captureClockStart\(bracketSession\)\)\)/);
  assert.match(socket,/session=buffer.begin\(wall,elapsed\);\s*clockStartWall=wall;clockStartElapsed=elapsed;/);
  assert.match(socket,/return expected!=0L&&expected==currentSession\(\)\s*\?new CaptureClockBracket.Point\(clockStartWall,clockStartElapsed\):null/);
  assert.match(pane,/observer.close\(\);\s*final boolean bracketEndBound=snapshot.session==bracketSession&&\s*bracket.captureEnded/);
  assert.match(pane,/bracket.finish\(sampler.attempts\(\),restTimingEntries,points\)/);
  assert.match(pane,/final String originalCapture=encode\(snapshot,riskInputs\)/);
  assert.match(pane,/BracketMarketClockNote.describe\(proof,snapshot,restTimingEntries\)/);
  assert.match(pane,/if\(bracketMode\)showLiveReceipt\(id,run,at,finalStage,attempts,recovery,previous,regression,anchorWall,anchorElapsed,restTiming,false\)/);
  assert.match(pane,/final LiveRecoveryWindow recovery=live&&!rollingMode&&id==generation&&rateWait/);
  assert.match(read(base+"LiveRecoveryWindow.java"),/return !bracketMode\|\|candidate.historicalOnly\(\)\?candidate:null/);
  assert.match(pane,/generation\+\+;cancelBracketProbe\(\);closeLive\(\)/);
  assert.match(pane,/private void closeLive\(\)\{cancelBracketProbe\(\);PublicObservationSocket q=liveSocket;if\(q!=null\)q.close\(\);\}/);
  assert.match(pane,/if\(bracketReader!=null\)\{\s*try\{bracketReader.close\(\);\}/);
  assert.match(session,/captureEnded\(CaptureClockBracket.Point actual\)/);
  assert.match(session,/for\(int i=0;i<5;i\+\+\)/);
  assert.match(session,/ClockEvidence.Sample sample=reader.read\(cap\)/);
  assert.match(bracket,/RestClockLedger.audit\(start.wall,start.mono,end.wall,end.mono,attempts,rest\).verified!=RestClockLedger.COUNT/);
  assert.match(bracket,/if\(lo>hi\|\|hi-lo>300L/);
  assert.match(window,/RESERVE=PRE\+GAP\+MARKET/);
  assert.match(note,/仅诊断，原行情门结果不变/);
  for(const source of [session,bracket,window,note])assert.doesNotMatch(source,/setCurrentTimeMillis|evaluateJavascript|publish\(|\/trade\//);
});

test("frozen bracket capture reaches strict replay before independent post sampling; historical receipt survives delay",async()=>{
  const {runInNewContext}=await import("node:vm");
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"),js=read("../../../tools/runtime-risk-proof/live-pane.js");
  const early=pane.indexOf("final String originalCapture=encode(snapshot,riskInputs)");
  const dispatch=pane.indexOf("chunks(run,originalCapture,false)",early);
  const post=pane.indexOf("bracket.finish(sampler.attempts(),restTimingEntries,points)",early);
  assert.ok(early>=0&&dispatch>early&&post>dispatch);
  assert.match(pane.slice(early,post),/if\(id!=generation\|\|run!=job\|\|web==null\|\|bracketProbe!=bracketReader\|\|/);
  assert.match(pane,/else if\(!bracketMode\)chunks\(run,captured,false\)/);
  assert.match(pane,/final long at=bracketMode&&captureWall>0L\?captureWall:System.currentTimeMillis\(\)/);
  assert.match(js,/Date.now\(\)-packet.wall>15000/);
  const NOW=1798446680728;
  let now=NOW, calls=0;
  const panels=new Map(), globals=new Map();
  const win={
    beginClosedFeed(id){ctx.activeFeed={id,periods:{}};},
    cancelClosedFeed(){ctx.activeFeed=undefined;},
  };
  const ctx={window:win,document:{querySelector(k){if(!panels.has(k))panels.set(k,{textContent:""});return panels.get(k);}},
    Date:{now:()=>now}, TextDecoder,Uint8Array,atob,clearTimeout,setTimeout,
    pythonRuntime:{globals:{set:(k,v)=>globals.set(k,v),delete:k=>globals.delete(k)},
      runPython(){calls++;const input=JSON.parse(globals.get("_live_native_text"));
      assert.equal(input.packet.wall,NOW);return JSON.stringify({ready:false,publish:false,
        reason:"实时行情未就绪 · 逐笔成交时间比采集时间晚 777 毫秒，禁止使用未来报价"});}}};
  runInNewContext(js,ctx);
  const chunk=Buffer.from(JSON.stringify({wall:NOW})).toString("base64");
  win.beginClosedFeed(1);win.beginLiveEvidence(1,"",false);
  now=NOW+1000;win.pushLiveEvidenceChunk(1,0,1,chunk);win.finishLiveEvidence(1);
  assert.equal(calls,1);assert.match(win.liveDiagnosticReceipt(1),/逐笔成交时间比采集时间晚 777/);
  now=NOW+17500;
  assert.match(win.liveDiagnosticReceipt(1),/逐笔成交时间比采集时间晚 777/);
  win.finishLiveEvidence(1);assert.equal(calls,1);
  // If a packet arrives only after post samples, the unmodified 15s gate
  // rejects it before Python. Retained old receipts never cross run/cancel.
  win.beginClosedFeed(2);win.beginLiveEvidence(2,"",false);
  assert.equal(win.liveDiagnosticReceipt(1),null);
  win.pushLiveEvidenceChunk(2,0,1,chunk);win.finishLiveEvidence(2);
  assert.equal(calls,1);assert.match(win.liveDiagnosticReceipt(2),/采集证据超时或校验失败/);
  win.cancelClosedFeed();assert.equal(win.liveDiagnosticReceipt(2),null);
  win.beginClosedFeed(3);win.beginLiveEvidence(3,"",false);win.finishLiveEvidence(2);
  assert.equal(win.liveDiagnosticReceipt(2),null);assert.equal(win.liveDiagnosticReceipt(3),null);
});

test("strictly denied prefix can finish only a separate bounded clock diagnostic",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), socket=read(base+"PublicObservationSocket.java"),
    bracket=read(base+"CaptureClockBracket.java"), session=read(base+"CaptureBracketSession.java"),
    note=read(base+"RejectedPrefixClockNote.java");
  assert.match(pane,/if\(deniedPrefix!=null&&!"继续读取".equals\(v\)&&!"条件校时继续读取".equals\(v\)\)deniedPrefix.set\(prefix\)/);
  const start=pane.indexOf('if(!("继续读取".equals(prefix)||conditionalCollection)||!observer.readyForReads()||id!=generation)');
  assert.match(pane,/boolean conditionalCollection=bracketMode&&referenceEvidence!=null&&"条件校时继续读取".equals\(prefix\)/);
  const end=pane.indexOf("final PublicObservationSocket transport=observer",start);
  assert.ok(start>=0&&end>start);
  const denied=pane.slice(start,end);
  assert.match(denied,/bracketMode&&id==generation&&bracketProbe==bracketReader&&deniedPrefix!=null/);
  assert.match(denied,/rejected.session==bracketSession/);
  assert.match(denied,/RejectedPrefixClockNote.bind\(prefix,points\)/);
  assert.match(denied,/observer.freezeDeniedPrefix\(bracketSession,rejected\)/);
  assert.match(denied,/frozen!=null&&bracket.captureEnded\(frozen\)/);
  assert.match(denied,/bracket.finishRejectedPrefix\(0,points\)/);
  assert.match(denied,/bracketText=note.describe\(partial\)/);
  assert.match(denied,/return;\s*}\s*}\s*$/);
  assert.doesNotMatch(denied,/chunks\s*\(run|livePacket\s*=|complete\s*=|sampler\s*=|\.readOne\(/);
  assert.match(socket,/synchronized CaptureClockBracket.Point freezeDeniedPrefix/);
  assert.match(socket,/prefix.startWall!=clockStartWall\|\|prefix.startElapsed!=clockStartElapsed/);
  const close=socket.indexOf("close();",socket.indexOf("synchronized CaptureClockBracket.Point freezeDeniedPrefix"));
  const point=socket.indexOf("return new CaptureClockBracket.Point(wall,elapsed)",close);
  assert.ok(close>=0&&point>close);
  assert.match(session,/finishRejectedPrefix\(int attempts,List<CaptureClockBracket.Point> exactPrefix\)/);
  assert.match(session,/validRejectedPrefixCoordinates\(start,end,exactPrefix,attempts\)/);
  assert.match(bracket,/else if\(RestClockLedger.audit\(start.wall,start.mono,end.wall,end.mono,attempts,rest\).verified!=RestClockLedger.COUNT\)/);
  assert.match(note,/REST 0\/19，绝非完整行情准入/);
  assert.match(note,/原行情拒绝保持有效，不发布/);
});


test("explicit reference mode preserves original admission and separate bounded historical receipt",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), session=read(base+"CaptureBracketSession.java"),
    evidence=read(base+"ClockReferenceEvidence.java"), js=read("../../../tools/runtime-risk-proof/live-pane.js");
  assert.match(pane,/ClockReferenceEvidence.provisional\(bracketSession,bracket.provisionalSamples\(\),networkBefore\)/);
  assert.match(pane,/boolean conditionalCollection=bracketMode&&referenceEvidence!=null&&"条件校时继续读取".equals\(prefix\)/);
  assert.match(pane,/ClockReferenceEvidence.complete\(snapshot.session,sampler.attempts\(\),/);
  assert.match(pane,/bracket.takeFullReferenceSamples\(\),networkBefore,ClockReferenceEvidence.networkClock\(\)/);
  assert.match(pane,/referenceChunks\(run,originalCapture,reference\)/);
  assert.match(session,/referenceSamples=new FullReferenceSamples\(pre,post\)/);
  assert.match(session,/referenceSamples=null;return result/);
  assert.match(evidence,/if\(Build.VERSION.SDK_INT<33\)return null/);
  assert.match(evidence,/SystemClock.currentNetworkTimeClock\(\).millis\(\)/);
  assert.match(evidence,/attempts!=19/);
  assert.match(js,/referenceRun=reference===true&&!profile&&!hold/);
  assert.match(js,/output.ready!==false\|\|typeof output.prefix_ok/);
  assert.match(js,/checked\?\.collection_allowed===true&&checked.conditional_historical===false&&checked.ready===false&&checked.publish===false/);
  assert.match(js,/Date.now\(\)-packet.wall>15000/);
  assert.match(js,/Date.now\(\)-packet.wall>32000/);
  assert.match(js,/output\?\.conditional_historical===true&&output\?\.collection_allowed===false&&output\?\.ready===false&&output\?\.publish===false/);
  const start=js.indexOf("window.beginClockReference="),end=js.indexOf("const rollingStages=",start);
  assert.ok(start>=0&&end>start);
  const ref=js.slice(start,end);
  // Reference diagnostic remains completely independent even though the
  // separate foreground bridge now intentionally starts a Worker.
  assert.doesNotMatch(ref,/rollingAction|startRollingPane|rollingRun|publishPlan/);
  assert.doesNotMatch(ref,/evaluateShadow\(|startHandshake\(|postMessage\(/);
});


test("explicit independent history entry is REST-only and fails closed without affecting realtime",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), lab=read("../../../tools/android-runtime-lab/assets/lab.js"),
    py=read("../../../tools/android-runtime-lab/assets/closed_feed.py");
  assert.match(pane,/refresh.setText\("独立历史收盘核验（不发布）"\)/);
  assert.match(pane,/refresh.setOnClickListener\(v -> poll\(false\)\)/);
  assert.match(pane,/final boolean independentHistory=!live/);
  assert.match(pane,/independentHistory&&!historicalRecovery\)send\("window.beginIndependentHistory/);
  assert.match(pane,/if\(live\)\{\s*markAcquisitionStart\(start\);[\s\S]*?observer=new PublicObservationSocket\(\)/);
  assert.match(pane,/if\(live&&"1m".equals\(PERIODS\[i\]\)\)/);
  assert.match(pane,/window.finishIndependentHistory/);
  assert.match(lab,/Boolean\(activeFeed.independent\)!==independent/);
  assert.match(lab,/payload.history=JSON.parse\(proofText\)/);
  assert.match(lab,/result.history\?\.confirmed!==true \|\| result.history\?\.live_ready!==false/);
  assert.match(py,/verify_independent_history\(payload\["history"\], pairs, records, at\)/);
  assert.match(py,/found = \[\] if gate else detect\(view, STRATEGY, trace\)/);
});


test("rolling automatic recovery is foreground-only, bounded and starts from new public evidence",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"),socket=read(base+"PublicObservationSocket.java"),
    policy=read(base+"RollingReconnectPolicy.java");
  assert.match(socket,/if\(!closed&&rolling!=null&&rolling.active\(\)&&retryable&&timingFailure\(\)==null\)wireEnded=true/);
  assert.match(socket,/!\(t instanceof javax.net.ssl.SSLException\)&&!\(t instanceof java.net.ProtocolException\)/);
  assert.match(pane,/if\(rollingMode&&timing!=null\)rollingCause=RollingReconnectPolicy.Cause.TERMINAL/);
  assert.match(pane,/rollingQuietUntil=now\+ClosedPairPolicy.LIVE_BUDGET_MS/);
  assert.match(pane,/now < rollingQuietUntil/);
  assert.match(policy,/MAX_RETRIES=3/);
  assert.match(policy,/QUIET_MS=300000L/);
  const start=pane.indexOf("private boolean armRollingRecovery("),end=pane.indexOf("private void armRecovery(",start);
  assert.ok(start>=0&&end>start);
  const retry=pane.slice(start,end);
  assert.match(retry,/pendingRollingRecovery!=plan/);
  assert.match(retry,/id==generation&&run==job&&ready&&web!=null&&getWindowVisibility\(\)==VISIBLE&&\s*isAttachedToWindow\(\)&&selectedRisk.equals\(riskDraft\)&&!riskDraft.isEmpty\(\)&&lastAcquisitionStart\(\)==expectedStart/);
  assert.match(retry,/plan.take\(at,active&&volumeReady\(System.currentTimeMillis\(\)\),rateWait\(at\),Math.max\(rollingWait\(at\),ClosedPairPolicy.PUBLIC_QUOTA.remaining\(at\)\)\)/);
  assert.match(retry,/cancelPendingRollingRecovery\(\);rollingRunning=false;enable\(ready\)/);
  assert.match(retry,/if\(!retry\)\{[^\n]*return;\}/);
  assert.match(retry,/rollingRetries=plan.attempt;[\s\S]*?poll\(true,null,false,true\)/);
  assert.doesNotMatch(retry,/startRollingPane|continueRolling|\.readOne\(|\.readCandles\(|rehearseAfterIndependentValidation|new PublicObservationSocket/);
  for(const prefix of ["onDetachedFromWindow()","onWindowVisibilityChanged(int visibility)","setRiskDraft(String value)"]){
    const i=pane.indexOf(prefix);
    assert.ok(i>=0);assert.match(pane.slice(i,i+800),/cancelPendingRollingRecovery\(\)/);
  }
});

test("rolling positive candidate can only rehearse a private transaction on current native evidence",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"),controller=read(base+"RollingForegroundController.java"),
    journal=read(base+"LocalStrategyJournal.java"),worker=read("../../../tools/runtime-risk-proof/risk-worker.js"),
    bridge=read("../../../tools/runtime-risk-proof/live-pane.js");
  assert.match(worker,/if\(passed===true&&serialMode\)/);
  assert.match(worker,/v.at!==at\|\|JSON.stringify\(v\).length>120000/);
  assert.match(bridge,/if\(v.independent_candidate\)\{[\s\S]*?safe.rehearsal=\{ticket:x.ticket,limits:x.limits,quote:x.quote,at:x.at\}/);
  const start=pane.indexOf("private LocalStrategyJournal.Rehearsal rehearseRolling("),end=pane.indexOf("private RollingOutcome continueRolling(",start);
  assert.ok(start>=0&&end>start);
  const rehearsal=pane.slice(start,end);
  assert.match(rehearsal,/receiptInteger\(ticket,"market_time"\)!=marketTime\|\|receiptInteger\(ticket,"created"\)!=at/);
  assert.match(rehearsal,/maxActive!=receiptInteger\(claimed,"max_active"\)/);
  assert.match(rehearsal,/RollingDecisionGuard.current\(batch,clock.wall\(\),clock.elapsed\(\),at,marketTime,deadline\)&&\s*observer.currentRollingAcknowledgement\(ack,batch.session\)/);
  assert.match(rehearsal,/if\(!fresh.getAsBoolean\(\)\)return LocalStrategyJournal.Rehearsal.STALE/);
  assert.match(rehearsal,/result=journal.rehearseCurrent\(ticket.toString\(\),limits,at,fresh\);\s*\}finally\{journal.close\(\);\}\s*return fresh.getAsBoolean\(\)\?result:LocalStrategyJournal.Rehearsal.STALE/);
  assert.match(pane,/if\(result==LocalStrategyJournal.Rehearsal.STALE\)\{\s*decisionView=null;\s*return RollingForegroundController.Decision.INCOMPLETE/);
  assert.match(pane,/if\(result==LocalStrategyJournal.Rehearsal.DENIED\)\{[\s\S]*?return RollingForegroundController.Decision.WITHHELD/);
  assert.match(journal,/rehearseCurrent[\s\S]*?write\(source,limits,at,false,current\);\s*requireCurrent\(current\)/);
  assert.match(journal,/db.beginTransaction\(\);\s*try \{\s*requireCurrent\(current\)/);
  assert.match(journal,/LocalPublicationGate.reject\(candidate,active,seen,limits,at\);\s*requireCurrent\(current\)/);
  assert.match(journal,/new Object\[\]\{candidate.id,candidate.signal,candidate.expires,json.toString\(\)\}\);\s*requireCurrent\(current\);[\s\S]*?event\(db,candidate.id,at,[\s\S]*?requireCurrent\(current\);/);
  assert.match(journal,/catch\(StaleEvidence e\)\{return Rehearsal.STALE;\}/);
  assert.doesNotMatch(pane,/storeSyntheticCurrentForSelfTest/);
  assert.doesNotMatch(rehearsal,/storeAfterIndependentValidation|evaluateJavascript|send\(|publishPlan/);
  assert.match(controller,/if\(port.elapsed\(\)<=decisionDeadline&&port.current\(ack\)\)/);
  assert.match(journal,/String rehearseAfterIndependentValidation[\s\S]*?return write\(source,limits,at,false\)/);
  assert.match(journal,/if\(commit\)db.setTransactionSuccessful\(\)/);
});


test("known eight-period rollback requires persisted incident coordinates and strict fresh-session proof",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"),socket=read(base+"PublicObservationSocket.java"),
    fence=read(base+"RollingVolumeFence.java"),worker=read("../../../tools/runtime-risk-proof/risk-worker.js"),
    py=read("../../../tools/runtime-risk-proof/continuous_observation.py");
  assert.match(socket,/close\(\);\s*if\(volumeStopListener!=null\)volumeStopListener.accept\(formingVolumeStop.regression\(\)\)/);
  assert.match(pane,/observer.setVolumeStopListener\(regression->rememberVolumeIncident\(getContext\(\),regression\)\)/);
  assert.match(pane,/volumeFence.add\(regression.affectedPeriod\(\),regression.affectedOpen\(\),regression.receivedWall\(\)\);[\s\S]*?volumeQuietUntil=SystemClock.elapsedRealtime\(\)\+RollingVolumeFence.QUIET_MS;\s*persistVolumeFence/);
  assert.match(pane,/volumeWait\(wall,SystemClock.elapsedRealtime\(\)\)==0L/);
  assert.match(pane,/if\(rollingMode&&!volumeReady\(clock.wall\(\)\)\)/);
  assert.match(pane,/packet.put\("volumeRecovery",coordinates\)/);
  assert.match(pane,/observer.continueAfterVerifiedInitial\(snapshot,start\+ClosedPairPolicy.LIVE_BUDGET_MS\)/);
  assert.match(pane,/!observer.readyForReads\(\)\|\|!completeVolumeRecovery\(getContext\(\),incidents,first\)/);
  assert.match(pane,/volumeFence.clear\(incidents,recoveryCoordinates\(proof.getJSONArray\("confirmed"\)\)/);
  assert.match(pane,/rollingCause=RollingReconnectPolicy.Cause.VOLUME/);
  assert.match(fence,/incidents.get\(i\)!=supplied.get\(i\)/);
  assert.match(fence,/Math.max\(open\+step,received\+QUIET_MS\)/);
  assert.match(worker,/if\(start&&Object.hasOwn\(packet,"volumeRecovery"\)\)/);
  assert.match(py,/recovery = verify_volume_recovery\(/);
  assert.match(py,/found\["closed"\] is not True/);
  assert.match(py,/result = check_live_recording\(packet, periods, inspection=inspect\)/);
});


test("rolling incomplete analysis cannot masquerade as a completed decision",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const controller=read(base+"RollingForegroundController.java"),pane=read(base+"ClosedAnalysisPane.java"),
    worker=read("../../../tools/runtime-risk-proof/risk-worker.js"),bridge=read("../../../tools/runtime-risk-proof/live-pane.js");
  assert.match(worker,/decision_completed:typeof passed==="boolean"/);
  assert.match(bridge,/typeof v\.decision_completed==="boolean"&&\(!v\.independent_candidate\|\|v\.decision_completed\)/);
  assert.match(pane,/complete\?RollingForegroundController\.Decision\.WITHHELD:RollingForegroundController\.Decision\.INCOMPLETE/);
  assert.match(controller,/case INCOMPLETE->"incomplete"/);
  assert.match(controller,/case WITHHELD->"observed"/);
  assert.match(bridge,/不能视为观望结论/);
});

test("measured 5m/15m/30m/1h settlement is an additional schedule guard, never relaxed pair or time evidence",()=>{
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const budget=read(base+"RollingRestBudget.java"), reader=read(base+"RollingPublicReader.java");
  const policy=read("../../../tools/runtime-risk-proof/closed_settlement_policy.py"),
    py=read("../../../tools/runtime-risk-proof/continuous_observation.py"),
    pack=read("../../../tools/runtime-risk-proof/prepare_inputs.py"),
    worker=read("../../../tools/runtime-risk-proof/risk-worker.js");
  assert.match(budget,/MEASURED_SETTLE_MS=22000L/);
  assert.match(budget,/offset==0L&&\(step==300000L\|\|step==900000L\|\|step==1800000L\|\|step==3600000L\)\?MEASURED_SETTLE_MS:0L/);
  assert.match(budget,/if\(wait\+reserve>=deadline-e\)throw new ClosedPairPolicy.Failure\(ClosedPairPolicy.Reason.DEADLINE\)/);
  assert.match(reader,/row.getLong\("requested"\)-end<RollingRestBudget.settlementFloor\(step,offset\)/);
  assert.match(reader,/budget.before\(deadline,active,step,offset,false\)!=end/);
  assert.match(policy,/MEASURED_SETTLE_MS = 22000/);
  assert.match(policy,/MEASURED_SETTLEMENT_PERIODS = \("5m", "15m", "30m", "1h"\)/);
  assert.match(py,/verify_pair_settlement\(period, periods\[period\]\)/);
  assert.match(py,/verify_pair_settlement\(name, pair\)[\s\S]*?if not o.reconciled\(sid, name, pair\)/);
  assert.match(pack,/sources\["closed_settlement_policy.py"\]/);
  assert.match(worker,/const TOP=new Set\(\[[^\]]*"closed_settlement_policy.py"/);
});

test("explicit dual admission binds only the trade topic to the separate rolling protocol", () => {
  const base="../modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/";
  const pane=read(base+"ClosedAnalysisPane.java"), socket=read(base+"PublicObservationSocket.java");
  const py=read("../../../tools/runtime-risk-proof/dual_observation.py"),
    rolling=read("../../../tools/runtime-risk-proof/continuous_observation.py"),
    worker=read("../../../tools/runtime-risk-proof/risk-worker.js");
  assert.match(pane,/rollingDual=true;poll\(true,null,false,true\)/);
  assert.match(pane,/if\(dualMode\)observer=new PublicObservationSocket\(true\);\s*else observer=new PublicObservationSocket\(\)/);
  assert.match(socket,/this.topics=dual\?new String\[\]\{TOPICS\[0\]\}:TOPICS.clone\(\)/);
  assert.match(socket,/for\(String topic:topics\)/);
  assert.match(socket,/else if\(dual\)\{rejectDual\(\);return;\}/);
  assert.match(socket,/else if\(!dual&&Integer.valueOf\(0\).equals\(code\)/);
  assert.match(pane,/dualMode&&!volumeSnapshot\(\).isEmpty\(\)/);
  assert.match(pane,/encode\(prefix,new JSONObject\(\),java.util.Collections.emptyList\(\),observer.isDual\(\)\)/);
  assert.match(pane,/encodeRolling\(batch,update,observer.isDual\(\)\)/);
  assert.match(py,/require_nested\(self.records, at\)/);
  assert.match(rolling,/self.dual and "volumeRecovery" in packet/);
  assert.match(rolling,/if \(not self._mode\(packet\) or packet\["active"\] is not True/);
  assert.match(worker,/ContinuousObservation\(dual=_d\['packet'\].get\('admissionMode'\)=='closed-dual-v1'\)/);
});
