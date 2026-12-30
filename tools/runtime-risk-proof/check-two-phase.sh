#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$repo"
python tools/android-runtime-lab/pack.py backend "$tmp/base.json"
python tools/runtime-risk-proof/prepare_live.py backend "$tmp/base.json" "$tmp/live.json"
python tools/runtime-risk-proof/prepare_inputs.py backend "$tmp/live.json" "$tmp/risk.json"
(
  cd backend
  PYTHONPATH=.:tests python ../tools/runtime-risk-proof/prepare.py "$tmp/cases" "$tmp/base.json"
)
python - "$tmp/risk.json" "$tmp/pure" <<'PY'
import json,pathlib,sys
for fn,source in json.loads(pathlib.Path(sys.argv[1]).read_text()).items():
    p=pathlib.Path(sys.argv[2])/fn
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(source)
PY
PYTHONPATH="$tmp/pure:tools/runtime-risk-proof" python tools/runtime-risk-proof/check_two_phase.py "$tmp/cases/cases.json"
PYTHONPATH="$tmp/pure:tools/runtime-risk-proof" python tools/runtime-risk-proof/check_continuous_observation.py --strategy

# Exercise dual acquisition ordering and fail-closed behavior before a real soak.
PYTHONPATH="$tmp/pure:tools/runtime-risk-proof" python tools/runtime-risk-proof/check_dual_observation.py
