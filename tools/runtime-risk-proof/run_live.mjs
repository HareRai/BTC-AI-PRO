import {loadPyodide} from "pyodide";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const [sources, expected] = process.argv.slice(2);
assert.ok(sources && expected, "argument: packaged sources + host results");
const rt = await loadPyodide();
for (const [path,data] of Object.entries(JSON.parse(readFileSync(sources,"utf8")))) {
  if(path.includes("/")) rt.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
  rt.FS.writeFile(path,data);
}
rt.FS.writeFile("live_check.py",readFileSync(new URL("./live_check.py",import.meta.url),"utf8"));
const result = JSON.parse(rt.runPython("import json, live_check; json.dumps(live_check.check(),ensure_ascii=False)"));
assert.deepEqual(result,JSON.parse(readFileSync(expected,"utf8")));
console.log("Exact host/WASM transport gate parity:",Object.keys(result).length,"scenarios. Simulated only; no strategy publication.");
