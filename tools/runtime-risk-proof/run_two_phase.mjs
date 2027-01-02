import {loadPyodide} from "pyodide";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const [sources,cases,expected]=process.argv.slice(2);
assert.ok(sources&&cases&&expected);
const rt=await loadPyodide();
await rt.loadPackage("pydantic");
for(const [path,data] of Object.entries(JSON.parse(readFileSync(sources,"utf8")))) {
  if(path.includes("/"))rt.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
  rt.FS.writeFile(path,data);
}
for(const file of ["live_check.py","live_replay_check.py","input_check.py","two_phase_check.py","two_phase_positive.py"])
  rt.FS.writeFile(file,readFileSync(new URL("./"+file,import.meta.url),"utf8"));
rt.FS.writeFile("positive-cases.json",readFileSync(cases,"utf8"));
const result=JSON.parse(rt.runPython("import json,two_phase_check,two_phase_positive; json.dumps(dict(protocol=two_phase_check.check(),positive=two_phase_positive.check('positive-cases.json')),ensure_ascii=False)"));
assert.deepEqual(result,JSON.parse(readFileSync(expected,"utf8")));
console.log("Host/WASM original two-stage + positive synthetic parity:",Object.keys(result.protocol).length,result.positive.length,"scenarios; no publication.");
