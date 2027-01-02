const vm=require("node:vm"),assert=require("node:assert/strict"),fs=require("node:fs");
const s=fs.readFileSync(__dirname+"/product-native-port.js","utf8");
function setup(){
  const sent=[],workers=[],listeners=new Map();
  const port={onmessage:null,start(){},close(){this.closed=true;},postMessage(v){sent.push(JSON.parse(v));}};
  class Worker{
    constructor(url,opt){assert.equal(url,"risk-worker.js");assert.equal(opt.type,"module");workers.push(this);}
    postMessage(x){this.x=x;}
    terminate(){this.dead=true;}
  }
  const window={addEventListener:(k,v)=>listeners.set(k,v),removeEventListener:(k,v)=>{assert.equal(listeners.get(k),v);listeners.delete(k);}};
  vm.runInNewContext(s,{window,Worker,JSON,Set,Number});
  listeners.get("message")({data:"wrong",ports:[port]});assert.equal(sent.length,0);
  listeners.get("message")({data:"BTC_NATIVE_ONLY_V1",ports:[port]});assert.deepEqual(sent,[{channel:"ready"}]);assert.equal(listeners.size,0);
  return {port,workers,sent,call:x=>port.onmessage({data:JSON.stringify(x)})};
}
const a=setup();a.call({id:1,mode:"warm",raw:""});assert.equal(a.workers.length,1);
a.workers[0].onmessage({data:{id:1,result:{warm:true,ready:false,publish:false}}});
assert.deepEqual(a.sent[1],{id:1,result:{warm:true,ready:false,publish:false}});
const raw='{"reference_ns":1798798190346637097,"x":"\\n \u4e2d"}';
a.call({id:2,mode:"initial",raw,before:11,wall_before:13});assert.equal(a.workers[0].x.raw,raw);
a.workers[0].onmessage({data:{id:2,result:{refused:true,ready:false,publish:false}}});assert.equal(a.port.closed,true);
let b=setup();b.call({id:2,mode:"warm",raw:""});assert.equal(b.port.closed,true);assert.equal(b.sent[1].result.refused,true);
b=setup();b.call({id:1,mode:"take_native_pair",raw:"[]"});assert.equal(b.port.closed,true);
b=setup();b.call({id:1,mode:"warm",raw:""});b.workers[0].onmessage({data:{id:1,result:{ready:true,publish:false}}});assert.equal(b.sent[1].result.refused,true);
console.log("synthetic private port controls: exact raw, one bootstrap, serial, unauthorized mode, readiness refusal; actual worker test required");
