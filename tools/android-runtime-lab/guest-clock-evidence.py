"""Diagnostic-only host/guest wall-time brackets before/after online test.

No clock setting, calibration, market-time inference or effect on admission.
"""
import json
import subprocess
import sys
import time

adb, phase = sys.argv[1:3]
for _ in range(5):
    before, mono_before = time.time_ns(), time.monotonic_ns()
    try:
        r = subprocess.run([adb, "shell", "date", "+%s%3N"],
                           capture_output=True, text=True, timeout=3, check=True)
        raw = r.stdout.strip()
        if len(raw) != 13 or not raw.isascii() or not raw.isdigit():
            raise ValueError("unsupported guest date")
        guest = int(raw)
        after, mono_after = time.time_ns(), time.monotonic_ns()
        lo, hi = guest - after // 1_000_000, guest - before // 1_000_000
        print(json.dumps(dict(phase=phase, guest_ms=guest,
                              host_before_ns=before, host_after_ns=after,
                              host_mono_before_ns=mono_before, host_mono_after_ns=mono_after,
                              guest_minus_host_lo_ms=lo, guest_minus_host_hi_ms=hi,
                              host_wall_mono_drift_ns=(after-before)-(mono_after-mono_before)),
                         allow_nan=False), flush=True)
    except (ValueError, OSError, subprocess.SubprocessError):
        print(json.dumps(dict(phase=phase, available=False)), flush=True)
