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
  assert.match(transport,/if\(formingVolumeStop.failure\(\)!=null\)\{close\(\);return;\}/);
  assert.match(transport,/acknowledgements.contains\(\(String\)obj.opt\("dataType"\)\)/);
  assert.match(transport,/String early=formingVolumeStop.failure\(\)/);
  assert.match(read(base+"FormingVolumeStop.java"),/v.compareTo\(old.volume\)<0/);
  assert.match(buffer,/tradeTime<=wall&&wall-tradeTime<=10000L/);
  assert.match(buffer,/wall-minuteEnd>=59900L/);
  const beforeRead=pane.indexOf("String prefix=checkInitialFrames");
  const sampler=pane.indexOf("sampler=new ClosedPairPolicy",beforeRead);
  assert.ok(beforeRead>0&&sampler>beforeRead);
  assert.match(pane.slice(beforeRead,sampler),/if\(!"继续读取"\.equals\(prefix\)\|\|!observer\.readyForReads\(\)\|\|id!=generation\)\{[\s\S]*?return;/);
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
  assert.match(pane,/if\(live\)showLiveReceipt/);
  assert.match(pane,/if\(!live\)status.setText\("读取结束/);
  assert.ok(prepare.indexOf('id="live-diagnostic"')<prepare.indexOf('id="strategy-observation"'));
});
