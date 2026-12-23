"use strict";
const status = document.querySelector("#status"), button = document.querySelector("#run");

async function get(name) {
  const r = await fetch(name, {redirect:"error", credentials:"omit"});
  if (!r.ok) throw Error("bundled resource unavailable");
  return r;
}

async function boot() {
  const [python, source, test] = await Promise.all([
    loadPyodide({indexURL: new URL("./", location.href).href}),
    (await get("source-subset.json")).json(),
    (await get("lab.py")).text(),
  ]);
  for (const [path, text] of Object.entries(source)) {
    if (!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(path)) throw Error("invalid module path");
    python.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));
    python.FS.writeFile(path,text);
  }
  python.runPython(test);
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
