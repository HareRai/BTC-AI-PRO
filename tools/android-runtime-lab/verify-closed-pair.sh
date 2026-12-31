#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
base="$repo/apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis"
sources=("$base/ClosedPairPolicy.java" "$base/LiveReadGate.java" "$base/FormingVolumeStop.java" "$base/LiveFrameBuffer.java" "$base/LiveRecoveryWindow.java" "$repo/tools/android-runtime-lab/ClosedPairPolicyCheck.java" "$repo/tools/android-runtime-lab/LiveReadGateCheck.java" "$repo/tools/android-runtime-lab/FormingVolumeStopCheck.java" "$repo/tools/android-runtime-lab/LiveRecoveryCheck.java" "$repo/tools/android-runtime-lab/FreshCaptureCheck.java" "$repo/tools/android-runtime-lab/HistoricalRecoveryCheck.java" "$base/HistoricalReadPacer.java" "$repo/tools/android-runtime-lab/HistoricalReadPacerCheck.java" "$base/ClockEvidence.java" "$base/ClockDiagnosticPolicy.java" "$repo/tools/android-runtime-lab/ClockDiagnosticCheck.java" "$base/RestClockLedger.java" "$repo/tools/android-runtime-lab/RestClockLedgerCheck.java" "$base/CaptureClockBracket.java" "$base/CaptureBracketSession.java" "$base/BracketWindowPolicy.java" "$base/RejectedPrefixClockNote.java" "$repo/tools/android-runtime-lab/RejectedPrefixClockCheck.java" "$repo/tools/android-runtime-lab/CaptureClockBracketCheck.java" "$repo/tools/android-runtime-lab/CaptureBracketSessionCheck.java" "$repo/tools/android-runtime-lab/BracketWindowPolicyCheck.java")
sources+=("$repo/tools/android-runtime-lab/LiveFrameBufferDiagnosticsCheck.java")
sources+=("$base/RollingFrameBuffer.java" "$repo/tools/android-runtime-lab/RollingFrameBufferCheck.java" "$base/RollingRestBudget.java" "$base/RollingForegroundController.java" "$repo/tools/android-runtime-lab/RollingControllerCheck.java")
sources+=("$base/RollingVolumeFence.java" "$repo/tools/android-runtime-lab/RollingVolumeFenceCheck.java" "$base/RollingDecisionGuard.java" "$base/RollingReconnectPolicy.java" "$repo/tools/android-runtime-lab/RollingReconnectCheck.java")
sources+=("$base/RollingRequestPacer.java" "$repo/tools/android-runtime-lab/RollingRequestPacerCheck.java")
if command -v javac >/dev/null; then javac --release 17 -d "$tmp" "${sources[@]}"
else java com.sun.tools.javac.Main -d "$tmp" "${sources[@]}"; fi
java -cp "$tmp" ClosedPairPolicyCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RollingRequestPacerCheck
mkdir -p "$tmp/java8"
java8=(-d "$tmp/java8" "$base/ClosedPairPolicy.java" "$base/HistoricalReadPacer.java" "$base/RollingRequestPacer.java" "$repo/tools/android-runtime-lab/StableNetworkWindow.java" "$repo/tools/android-runtime-lab/StableNetworkWindowCheck.java")
if command -v javac >/dev/null; then javac --release 8 "${java8[@]}"
# The slim local runtime has no ct.sym for Java 8. Still check Java 8
# syntax/class target; the actual CI lab always uses --release 8.
else java com.sun.tools.javac.Main -source 8 -target 8 "${java8[@]}"; fi
java -cp "$tmp/java8" org.btcaipro.rollinglab.StableNetworkWindowCheck
java -cp "$tmp" LiveReadGateCheck
java -cp "$tmp" FormingVolumeStopCheck

java -cp "$tmp" LiveRecoveryCheck
java -cp "$tmp" FreshCaptureCheck
java -cp "$tmp" expo.modules.btclocalanalysis.LiveFrameBufferDiagnosticsCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RollingFrameBufferCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RollingControllerCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RollingReconnectCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RollingVolumeFenceCheck
java -cp "$tmp" HistoricalRecoveryCheck
java -cp "$tmp" HistoricalReadPacerCheck
java -cp "$tmp" expo.modules.btclocalanalysis.ClockDiagnosticCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RestClockLedgerCheck
java -cp "$tmp" expo.modules.btclocalanalysis.CaptureClockBracketCheck
java -cp "$tmp" expo.modules.btclocalanalysis.CaptureBracketSessionCheck
java -cp "$tmp" expo.modules.btclocalanalysis.BracketWindowPolicyCheck
java -cp "$tmp" expo.modules.btclocalanalysis.RejectedPrefixClockCheck
# Complete original replay against independent fresh sessions and mixed old evidence.
python3 "$repo/tools/runtime-risk-proof/check_fresh_recovery.py"

python3 "$repo/tools/runtime-risk-proof/check_history_fallback.py"
