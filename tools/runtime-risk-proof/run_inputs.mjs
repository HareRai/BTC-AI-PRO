import {loadPyodide} from "pyodide";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const [sources, expected] = process.argv.slice(2);
assert.ok(sources && expected);
const rt=await loadPyodide();
await rt.loadPackage("pydantic");
for(const [path,data] of Object.entries(JSON.parse(readFileSync(sources,"utf8")))) {
  if(path.includes("/"))rt.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
  rt.FS.writeFile(path,data);
}
for(const file of ["live_check.py","input_check.py"])
  rt.FS.writeFile(file,readFileSync(new URL("./"+file,import.meta.url),"utf8"));
const result=JSON.parse(rt.runPython("import json,input_check; json.dumps(input_check.check(),ensure_ascii=False)"));
assert.deepEqual(result,JSON.parse(readFileSync(expected,"utf8")));
console.log("Exact host/WASM risk-input parity:",Object.keys(result).length,"scenarios. Simulated only.");
