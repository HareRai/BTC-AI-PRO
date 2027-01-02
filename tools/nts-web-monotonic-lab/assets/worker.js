"use strict";
const workerId=crypto.randomUUID();
self.onmessage=e=>{
 if(e.data?.phase==="warm"){self.postMessage({phase:"warm"});return;}
 if(e.data?.phase==="probe"){
  self.postMessage({phase:"probe",id:e.data.id,context:workerId,performance_us:Math.floor(performance.now()*1000),wall:Date.now()});
 }
};
