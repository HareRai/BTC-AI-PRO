#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$repo"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
PYTHONPATH=backend python tools/runtime-risk-proof/journal_gate_check.py "$tmp"
base=apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis
sources=("$base/LocalPublicationGate.java" "$base/LiveFrameBuffer.java" "$base/DecisionSessionGuard.java" tools/runtime-risk-proof/LocalPublicationGateCheck.java tools/runtime-risk-proof/LiveFrameBufferCheck.java tools/runtime-risk-proof/DecisionSessionGuardCheck.java)
if command -v javac >/dev/null; then javac --release 17 -d "$tmp" "${sources[@]}"
else java com.sun.tools.javac.Main -d "$tmp" "${sources[@]}"; fi
java -cp "$tmp" LocalPublicationGateCheck "$tmp/gate.tsv"
java -cp "$tmp" LiveFrameBufferCheck
java -cp "$tmp" DecisionSessionGuardCheck
