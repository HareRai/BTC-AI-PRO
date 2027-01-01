const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
const read=n=>fs.readFileSync(n,"utf8");
const code=read("install.js"),probe=read("probe.js"),other=read("other-probe.js");
function ctx(){let count=0;const env={Worker:class{constructor(...a){count++;this.args=a;}terminate(){}},atob,TextDecoder,Uint8Array};env.window=env;return {env:vm.createContext(env),count:()=>count}}
const run=(c,s)=>vm.runInContext(s,c.env);
const a=ctx();assert.equal(run(a,probe),false);assert.equal(run(a,code),true);assert.equal(a.count(),1);
assert.equal(run(a,probe),true);assert.equal(run(a,probe),true);assert.equal(run(a,other),false);assert.equal(a.count(),1);
assert.equal(run(a,code),false);assert.equal(a.count(),1);
const stale=ctx();stale.env.ntsRollingBegin=()=>true;assert.equal(run(stale,code),false);assert.equal(stale.count(),0);assert.equal(run(stale,probe),false);
const bad=ctx();assert.throws(()=>run(bad,read("broken-install.js")));assert.equal(run(bad,probe),false);
const partial=ctx();assert.equal(run(partial,read("incomplete-install.js")),false);assert.equal(run(partial,probe),false);assert.equal(partial.count(),0);
run(a,'window.ntsRollingDispatch=undefined');assert.equal(run(a,probe),false);assert.equal(a.count(),1);
console.log("PASS one exact install, repeated read-only receipt, reject duplicate, wrong token, partial hook, prior hook, thrown install; no worker duplicated.");
