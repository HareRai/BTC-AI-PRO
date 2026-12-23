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
python3 "$repo/tools/runtime-risk-proof/live_replay_check.py"
python3 - "$repo/tools/runtime-risk-proof" "$temp/live-fixture.json" <<'PY'
import sys,json
sys.path.insert(0,sys.argv[1])
from live_replay_check import fixture
packet,periods=fixture()
with open(sys.argv[2],"w") as f: json.dump(dict(packet=packet,periods=periods),f)
PY
python3 - "$lab/closed-feed-check.py" "$temp/fixture.json" <<'PY'
import json, runpy, sys
with open(sys.argv[2], "w") as f:
    json.dump(runpy.run_path(sys.argv[1])["fresh"](), f)
PY
python3 -m http.server --bind 127.0.0.1 --directory "$assets" 48875 >"$temp/server.log" 2>&1 &
server=$!
sleep 1
node "$lab/local-pane-check.mjs" http://127.0.0.1:48875/ "$temp/fixture.json" "$temp/live-fixture.json"
