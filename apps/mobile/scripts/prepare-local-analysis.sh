#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
lab="$repo/tools/android-runtime-lab"
out="$repo/apps/mobile/modules/btc-local-analysis/android/src/main/assets/btc-local"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$out"
for file in lab.css lab.js lab.py closed_feed.py; do cp "$lab/assets/$file" "$out/$file"; done
cp "$repo/tools/runtime-risk-proof/live-pane.js" "$out/live-pane.js"
cp "$repo/tools/runtime-risk-proof/risk-worker.js" "$out/risk-worker.js"
# Native-only synthetic fixture, excluded from WebView resource allowlist.
fixture="$repo/tools/runtime-risk-proof/fixtures/native-journal-synthetic.json"
test "$(sha256sum "$fixture" | cut -d' ' -f1)" = '782910de17d7d553e2e1deb6f099100cd7d7895fedcfa87583f551d16584c1de'
cp "$fixture" "$out/synthetic-journal-fixtures.json"
# No live quote JavaScript, network capability, or JS bridge in the local analysis pane.
cat > "$out/index.html" <<'HTML'
<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; worker-src 'self'; style-src 'self';">
<link rel="stylesheet" href="lab.css"><script src="pyodide.js" defer></script><script src="lab.js" defer></script><script src="live-pane.js" defer></script>
<title>手机本地收盘观察</title></head>
<body><main><h2>实时准入核验（仅采集）</h2><pre id="live-diagnostic" role="status">未进行实时准入核验。</pre>
<h2>本地参考方案影子校验</h2><pre id="risk-shadow" role="status">未选择参考方案，未运行；不发布真实策略。</pre>
<h2>策略条件观察</h2><pre id="strategy-observation" role="status">观望：尚未读取。策略单未开放。</pre>
<h2>真实收盘 K 线</h2><p>公开行情由手机读取并核对，本页不发布策略单。</p><pre id="closed-feed" role="status">尚未读取</pre>
<h2>本地引擎自检</h2><p>以下自检为明确标记的模拟数据，不是实时行情。</p>
<button type="button" id="run" disabled>运行自检</button><pre id="status" role="status">正在加载本地引擎…</pre></main></body></html>
HTML
cat >> "$out/lab.css" <<'CSS'
pre { overflow-wrap:anywhere; }
html[data-theme="dark"] body { background:#111F30;color:#E2EAF6; }
html[data-theme="dark"] button { background:#172E44;color:#75E9CB; }
CSS
python3 "$lab/pack.py" "$repo/backend" "$tmp/base-source.json"
python3 "$repo/tools/runtime-risk-proof/prepare_live.py" "$repo/backend" "$tmp/base-source.json" "$out/source-subset.json"
python3 "$repo/tools/runtime-risk-proof/prepare_inputs.py" "$repo/backend" "$out/source-subset.json" "$out/risk-subset.json"
# Allow only the exact bundled top-level modules added by the local proof.
# Standalone lab is left unchanged.
python3 - "$out/lab.js" <<'PY2'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
a=r'if (!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(path)) throw Error("invalid module path");'
b=r'if (!/^app\/(?:[a-z_]+\/)?[a-z_]+\.py$/.test(path) && !["closed_feed.py","live_core.py","live_observation.py","dual_observation.py","cross_period_coherence.py","live_replay.py","public_contract.py","public_fields.py","reference_clock.py","interval_study.py","receipt_replay.py","projection_study.py","market_projection_study.py","native_capture_replay.py"].includes(path)) throw Error("invalid module path");'
assert s.count(a)==1
s=s.replace(a,b).replace('python.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));','if (path.includes("/")) python.FS.mkdirTree(path.slice(0,path.lastIndexOf("/")));')
p.write_text(s)
PY2
npm pack --cache "$tmp/npm-cache" --ignore-scripts --registry=https://registry.npmjs.org --pack-destination "$tmp" pyodide@314.0.8
blob="$tmp/pyodide-314.0.8.tgz"
actual="$(openssl dgst -sha512 -binary "$blob" | openssl base64 -A)"
test "$actual" = '74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ=='
for name in pyodide.js pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do
  tar -xOf "$blob" "package/$name" > "$out/$name"
  test -s "$out/$name"
done
tar -xOf "$blob" package/README.md > "$out/NOTICE.txt"

python3 "$repo/tools/runtime-risk-proof/prepare_wheels.py" "$out"

