#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
base="$repo/apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis"
sources=("$base/ClosedPairPolicy.java" "$base/LiveReadGate.java" "$repo/tools/android-runtime-lab/ClosedPairPolicyCheck.java" "$repo/tools/android-runtime-lab/LiveReadGateCheck.java")
if command -v javac >/dev/null; then javac --release 17 -d "$tmp" "${sources[@]}"
else java com.sun.tools.javac.Main -d "$tmp" "${sources[@]}"; fi
java -cp "$tmp" ClosedPairPolicyCheck
java -cp "$tmp" LiveReadGateCheck
