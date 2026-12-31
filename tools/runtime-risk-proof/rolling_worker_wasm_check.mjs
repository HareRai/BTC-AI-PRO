/** Synthetic VM transport plus actual bundled Pyodide/risk sources.
 * This is not a browser, native socket, real market, or publication test.
 */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const assets=path.resolve(process.argv[2]);
const test=path.resolve(process.argv[3]);
const {loadPyodide}=await import(pathToFileURL(path.join(assets,"pyodide.mjs")).href);
const py=await loadPyodide({indexURL:assets+"/",jsglobals:{}});
await py.loadPackage("pydantic");
const risk=JSON.parse(fs.readFileSync(path.join(assets,"risk-subset.json"),"utf8"));
assert.ok(Object.hasOwn(risk,"continuous_observation.py"));
assert.ok(Object.hasOwn(risk,"closed_settlement_policy.py"));
assert.equal(Object.hasOwn(risk,"reference_clock.py"),false);
const dir="/rolling-test"; py.FS.mkdir(dir);
for(const [name,source] of Object.entries(risk)){
  assert.match(name,/^(?:app\/(?:[a-z_]+\/)?[a-z_]+|[a-z_]+)\.py$/);
  const target=dir+"/"+name;
  if(name.includes("/"))py.FS.mkdirTree(target.slice(0,target.lastIndexOf("/")));
  py.FS.writeFile(target,source);
}
py.FS.writeFile(dir+"/check_continuous_observation.py",fs.readFileSync(test,"utf8"));
py.runPython("import sys;sys.path.insert(0,'/rolling-test')");
py.runPython("from check_continuous_observation import check\ncheck(True)");
const fixture=JSON.parse(py.runPython(`
import json
from types import SimpleNamespace
from check_continuous_observation import initial, checkpoint, pair, SETTINGS
p, periods = initial()
seq=SimpleNamespace(next_frame=len(p["frames"]))
packets=[]
for offset in (90000,110000,120000,127000):
    rest=[dict(kind="period",name="1m",pair=pair("1m",122000))] if offset==127000 else None
    batch=checkpoint(seq,offset,rest=rest)
    packets.append(batch)
    seq.next_frame+=len(batch["frames"])
json.dumps(dict(packet=p,periods=periods,profile=SETTINGS,batches=packets),ensure_ascii=False)
`));
let now=fixture.packet.wall;
function worker(){
  let closed=false;
  const messages=[];
  const self={location:{href:"https://appassets.androidplatform.net/assets/btc-local/risk-worker.js"},
    postMessage:m=>messages.push(structuredClone(m)),close:()=>{closed=true;}};
  const ctx={self,URL,Date:class extends Date{static now(){return now}},
    loadPyodide:async()=>py,fetch:async()=>({ok:true,json:async()=>risk})};
  const source=fs.readFileSync(path.join(assets,"risk-worker.js"),"utf8")
    .replace('import {loadPyodide} from "./pyodide.mjs";','');
  vm.createContext(ctx);vm.runInContext(source,ctx);
  return {messages,closed:()=>closed,send:async data=>{assert.equal(closed,false);await self.onmessage({data})}};
}
const w=worker();
const id=500;
await w.send({id,mode:"warm"});
assert.equal(w.closed(),false,"exact bundled rolling sources must pass worker boot");
await w.send({id,mode:"rolling_start",packet:fixture.packet,periods:fixture.periods,profile:fixture.profile});
assert.deepEqual(w.messages.at(-1),{id,stage:"rolling-started",accepted:true,next_frame:fixture.packet.frames.length,ready:false,publish:false});
for(const [i,packet] of fixture.batches.entries()){
  now=packet.wall;
  await w.send({id,mode:"rolling_step",packet});
  assert.deepEqual(w.messages.at(-1),{id,stage:"rolling-batch",accepted:true,next_frame:packet.first+packet.frames.length,ready:i!==2,publish:false,needs:i===2?["period:1m"]:[]});
}
await w.send({id,mode:"rolling_shadow"});
assert.deepEqual(w.messages.at(-1),{id,stage:"rolling-shadow",evaluated_families:6,ready:false,publish:false});
await w.send({id,mode:"rolling_step",packet:fixture.batches.at(-1)});
assert.equal(w.closed(),true);
assert.equal(w.messages.at(-1).stage,"failed");
assert.equal(w.messages.at(-1).publish,false);
const bad=worker();now=fixture.packet.wall+15001;
await bad.send({id:501,mode:"rolling_start",packet:fixture.packet,periods:fixture.periods,profile:fixture.profile});
assert.equal(bad.closed(),true);
assert.equal(bad.messages.at(-1).stage,"failed");
// The actual Android 3499/3500 discrepancy must be a terminal typed
// denial, never a relaxed gate or a generic success.
const shortGap=structuredClone(fixture.packet);
shortGap.riskInputs.premiumIndex.requested--;
shortGap.riskInputs.premiumIndex.received--;
const pacingDenied=worker();now=fixture.packet.wall;
await pacingDenied.send({id:514,serial:1,mode:"rolling_start",packet:shortGap,periods:fixture.periods,profile:fixture.profile});
assert.equal(pacingDenied.closed(),true);
assert.deepEqual(pacingDenied.messages.at(-1),{id:514,serial:1,stage:"failed",reason:"INITIAL_REST_PACING",publish:false});
const badClosed=structuredClone(fixture.periods);
badClosed["1m"][1].rows.at(-1).volume="11";
const strictDenied=worker();now=fixture.packet.wall;
await strictDenied.send({id:515,serial:1,mode:"rolling_start",packet:fixture.packet,periods:badClosed,profile:fixture.profile});
assert.equal(strictDenied.closed(),true);
assert.deepEqual(strictDenied.messages.at(-1),{id:515,serial:1,stage:"failed",reason:"INITIAL_STRICT_GATE",diagnostic:"PAIR_1m_MISMATCH",publish:false});
// Original dual strict gate rejects the exact +341ms lead pattern.
const futureFixture=JSON.parse(py.runPython(`
from check_continuous_observation import initial, bars, SETTINGS
from app.market import STEPS
from dual_observation import MODE
import live_core as core
def nested(period, offset):
    page=bars(period,offset)
    for row in page["rows"]:
        row.update(open="50000",close="50000",volume=str(STEPS[period]//60000))
    return page
p, rows=initial(nested)
p["admissionMode"]=MODE
p["frames"]=[f for f in p["frames"] if f["raw"]=="Ping" or core.TOPIC in f["raw"]]
raw=json.loads(p["frames"][-1]["raw"])
raw["data"][0]["T"]=p["wall"]+341
p["frames"][-1]["raw"]=json.dumps(raw)
json.dumps(dict(packet=p,periods=rows,profile=SETTINGS),ensure_ascii=False)
`));
const futureDenied=worker();now=futureFixture.packet.wall;
await futureDenied.send({id:516,serial:1,mode:"rolling_start",...futureFixture});
assert.equal(futureDenied.closed(),true);
assert.deepEqual(futureDenied.messages.at(-1),{id:516,serial:1,stage:"failed",reason:"INITIAL_STRICT_GATE",diagnostic:"MARKET_QUOTE_FUTURE",publish:false});
const cancelled=worker();now=fixture.packet.wall;
await cancelled.send({id:502,mode:"rolling_start",packet:fixture.packet,periods:fixture.periods,profile:fixture.profile});
await cancelled.send({id:502,mode:"rolling_close"});
assert.equal(cancelled.closed(),true);
const privateFixture=JSON.parse(py.runPython(`
import json
from types import SimpleNamespace
from check_continuous_observation import initial, checkpoint, varying_bars, SETTINGS
p, periods=initial(varying_bars)
seq=SimpleNamespace(next_frame=len(p["frames"]))
first=checkpoint(seq,90000)
seq.next_frame+=len(first["frames"])
second=checkpoint(seq,91000)
json.dumps(dict(packet=p,periods=periods,profile=SETTINGS,first=first,second=second),ensure_ascii=False)
`));
const decision=worker();now=privateFixture.packet.wall;
const id2=503;
await decision.send({id:id2,serial:1,mode:"rolling_start",packet:privateFixture.packet,periods:privateFixture.periods,profile:privateFixture.profile});
now=privateFixture.first.wall;
await decision.send({id:id2,serial:2,mode:"rolling_step",packet:privateFixture.first});
assert.equal(decision.messages.at(-1).diagnostic,"READY");
assert.equal(decision.messages.at(-1).observed_wall,now);
await decision.send({id:id2,serial:3,mode:"rolling_prepare"});
assert.deepEqual(decision.messages.at(-1),{id:id2,serial:3,stage:"rolling-prepared",prepared:true,ready:false,publish:false});
now=privateFixture.second.wall;
await decision.send({id:id2,serial:4,mode:"rolling_step",packet:privateFixture.second});
await decision.send({id:id2,serial:5,mode:"rolling_finalize"});
const {analysis:summary,...negativeEnvelope}=decision.messages.at(-1);
assert.deepEqual(negativeEnvelope,{id:id2,serial:5,stage:"rolling-finalized",decision_completed:true,independent_candidate:false,ready:false,publish:false});
assert.deepEqual(Object.keys(summary).sort(),["as_of","at","families","periods","reason"]);
assert.equal(summary.at,now);assert.ok(summary.as_of<=summary.at);
assert.equal(summary.periods.length,8);assert.equal(summary.families.length,6);
assert.ok(summary.periods.every(x=>[-1,0,1].includes(x)));
assert.ok(summary.families.every(x=>[0,1,2].includes(x)));
await decision.send({id:id2,serial:6,mode:"rolling_finalize"});
assert.deepEqual(decision.messages.at(-1),{id:id2,serial:6,stage:"rolling-finalized",decision_completed:false,independent_candidate:false,ready:false,publish:false});
now+=2001;
await decision.send({id:id2,serial:7,mode:"rolling_prepare"});
assert.equal(decision.closed(),true);
assert.equal(decision.messages.at(-1).stage,"failed");

// Synthetic positive envelope fixture checks transport only. This does not
// represent an original-engine signal; the real negative result above and
// existing two-phase original-engine tests retain their independent meaning.
const positive=worker();now=privateFixture.packet.wall;
await positive.send({id:505,serial:1,mode:"rolling_start",packet:privateFixture.packet,periods:privateFixture.periods,profile:privateFixture.profile});
now=privateFixture.first.wall;
await positive.send({id:505,serial:2,mode:"rolling_step",packet:privateFixture.first});
await positive.send({id:505,serial:3,mode:"rolling_prepare"});
now=privateFixture.second.wall;
await positive.send({id:505,serial:4,mode:"rolling_step",packet:privateFixture.second});
py.runPython("import two_phase_eval\n_original_rolling_decision=two_phase_eval.decision_on_fresh_observation\ntwo_phase_eval.decision_on_fresh_observation=lambda a,s,f,r,at:dict(state='候选通过二次独立校验',publish=False,ticket={'fixture':'synthetic'},limits={'max_active':2},quote={'symbol':'BTC-USDT'},at=at)");
try{
  await positive.send({id:505,serial:5,mode:"rolling_finalize"});
  const {analysis:positiveSummary,...positiveEnvelope}=positive.messages.at(-1);
  assert.deepEqual(positiveEnvelope,{id:505,serial:5,stage:"rolling-finalized",decision_completed:true,independent_candidate:true,ready:false,publish:false,
    rehearsal:{ticket:{fixture:"synthetic"},limits:{max_active:2},quote:{symbol:"BTC-USDT"},at:now}});
}finally{py.runPython("two_phase_eval.decision_on_fresh_observation=_original_rolling_decision\ndel _original_rolling_decision");}
await positive.send({id:505,serial:6,mode:"rolling_finalize"});
assert.equal(Object.hasOwn(positive.messages.at(-1),"rehearsal"),false);
assert.equal(positive.messages.at(-1).decision_completed,false);

// Actual Python/WASM volume fence proof is sent only with exact native serial.
const recovery=worker();now=fixture.packet.wall;
const affected=Math.floor(fixture.packet.startWall/60000)*60000-360000;
const recoveryPacket={...fixture.packet,volumeRecovery:[{period:"1m",open:affected,priorReceipt:affected+1000}]};
await recovery.send({id:506,serial:1,mode:"rolling_start",packet:recoveryPacket,periods:fixture.periods,profile:fixture.profile});
assert.deepEqual(recovery.messages.at(-1),{id:506,serial:1,stage:"rolling-started",accepted:true,next_frame:fixture.packet.frames.length,ready:false,publish:false,volume_recovery:{confirmed:["1m:"+affected],outside:[]}});
await recovery.send({id:506,mode:"rolling_close"});
const early=worker();
const tooRecent=Math.floor(fixture.packet.startWall/60000)*60000-60000;
await early.send({id:507,serial:1,mode:"rolling_start",packet:{...fixture.packet,volumeRecovery:[{period:"1m",open:tooRecent,priorReceipt:tooRecent+1000}]},periods:fixture.periods,profile:fixture.profile});
assert.equal(early.closed(),true);
assert.equal(early.messages.at(-1).stage,"failed");
assert.equal(early.messages.at(-1).publish,false);

const frozen=worker();now=privateFixture.packet.wall;
await frozen.send({id:504,mode:"rolling_start",packet:privateFixture.packet,periods:privateFixture.periods,profile:privateFixture.profile});
await frozen.send({id:504,mode:"rolling_shadow"});
assert.equal(frozen.closed(),true);
assert.equal(frozen.messages.at(-1).stage,"failed");
console.log("ACTUAL_WASM_ROLLING_PASS: strict initial receipt, >95s incremental same session, closed boundary block/refresh, six-family original shadow, wrong sequence, expired start, cancellation, second original private decision and blocked frozen/stale worker action; no strategy output.");
