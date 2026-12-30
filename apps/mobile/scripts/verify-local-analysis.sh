#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
lab="$repo/tools/android-runtime-lab"
assets="$repo/apps/mobile/modules/btc-local-analysis/android/src/main/assets/btc-local"
temp="$(mktemp -d)"
server=
trap 'if [[ -n "$server" ]]; then kill "$server" 2>/dev/null || true; fi; rm -rf "$temp"' EXIT
python3 - "$assets/source-subset.json" "$temp/pure" <<'PY'
import json, pathlib, sys
for name, source in json.loads(pathlib.Path(sys.argv[1]).read_text()).items():
    p = pathlib.Path(sys.argv[2]) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(source)
PY
export PYTHONPATH="$temp/pure:$lab/assets"
bash "$lab/verify-closed-pair.sh"
python3 "$lab/closed-feed-check.py"
python3 "$lab/history-cache-check.py"
python3 "$repo/tools/runtime-risk-proof/live_replay_check.py"
# Replay captured real public trade frames, not synthetic live admission.
python3 "$repo/tools/runtime-risk-proof/check_recorded_trade_order.py"
python3 "$repo/tools/runtime-risk-proof/reference_clock_check.py" "$temp/reference-fixture.json"
node "$repo/tools/runtime-risk-proof/reference_clock_wasm_check.mjs" "$assets" "$temp/reference-fixture.json"
node "$repo/tools/runtime-risk-proof/rolling_pane_check.mjs" "$assets/live-pane.js"
node "$repo/tools/runtime-risk-proof/rolling_worker_wasm_check.mjs" "$assets" "$repo/tools/runtime-risk-proof/check_continuous_observation.py"
python3 - "$repo/tools/runtime-risk-proof" "$temp/live-fixture.json" <<'PY'
import sys,json,ast,pathlib
sys.path.insert(0,sys.argv[1])
from live_replay_check import fixture
packet,periods=fixture()
# Existing synthetic scenario, never actual user reference funds.
tree=ast.parse((pathlib.Path(sys.argv[1])/"input_check.py").read_text())
profile=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
             and any(isinstance(t,ast.Name) and t.id=="SETTINGS" for t in n.targets))
with open(sys.argv[2],"w") as f: json.dump(dict(packet=packet,periods=periods,profile=profile),f)
PY
python3 - "$lab/closed-feed-check.py" "$temp/fixture.json" <<'PY'
import json, runpy, sys
with open(sys.argv[2], "w") as f:
    json.dump(runpy.run_path(sys.argv[1])["fresh"](), f)
PY
# Match the native response CSP on both document and independent worker.
python3 - "$assets" >"$temp/server.log" 2>&1 <<'PY2' &
import http.server,functools,sys
class Local(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; style-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        super().end_headers()
http.server.ThreadingHTTPServer(("127.0.0.1",48875),functools.partial(Local,directory=sys.argv[1])).serve_forever()
PY2
server=$!
sleep 1
node "$lab/local-pane-check.mjs" http://127.0.0.1:48875/ "$temp/fixture.json" "$temp/live-fixture.json"
