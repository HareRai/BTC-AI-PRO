"""One best-effort OS automatic network-time refresh on a disposable AVD.

Runs before the first online instrumentation request. Never sets wall time,
changes time service configuration, accepts/denies market data, or retries
market capture. SNTP / host sync status are diagnostics, not UTC attestation.
"""
import json
import os
import subprocess
import sys
import time

ADB = sys.argv[1]
if os.environ.get("ANDROID_SERIAL") != "emulator-5554":
    raise SystemExit("Expected the isolated CI emulator serial")
DEADLINE = time.monotonic() + 40

def observe(label, args, limit=3):
    start = time.monotonic()
    result = {"phase": label, "host_wall_ns": time.time_ns()}
    try:
        remaining = min(limit, DEADLINE - start)
        if remaining <= 0:
            raise TimeoutError("preflight deadline")
        p = subprocess.run(args, capture_output=True, text=True, timeout=remaining)
        result.update(returncode=p.returncode, stdout=p.stdout, stderr=p.stderr)
    except (OSError, subprocess.SubprocessError, TimeoutError) as exc:
        result.update(error=type(exc).__name__)
    result["elapsed_ms"] = round((time.monotonic()-start)*1000)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return result

def shell(label, *args, limit=3):
    return observe(label, [ADB, "-s", "emulator-5554", "shell", *args], limit)

observe("host-sync", ["timedatectl", "show", "-p", "NTPSynchronized", "-p", "NTP"])
observe("host-chrony", ["chronyc", "tracking"])
auto = shell("auto-time", "settings", "get", "global", "auto_time")
shell("detector-before", "dumpsys", "time_detector")
shell("network-before", "cmd", "network_time_update_service", "dump")
help_result = shell("network-help", "cmd", "network_time_update_service", "help")
# Do not change auto_time or inject time. The OS alone decides whether to
# update wall time. Even a successful refresh is NOT proof of a correction.
if (auto.get("returncode") == 0 and auto.get("stdout", "").strip() == "1"
        and help_result.get("returncode") in (0, 255)
        and help_result.get("stdout", "").startswith("Network Time Update Service (network_time_update_service) commands:")
        and "force_refresh" in {line.strip() for line in help_result["stdout"].splitlines()}):
    shell("os-network-refresh", "cmd", "network_time_update_service", "force_refresh", limit=12)
else:
    print(json.dumps({"phase":"os-network-refresh", "skipped":"automatic time disabled/unconfirmed or command unavailable"}), flush=True)
shell("network-after", "cmd", "network_time_update_service", "dump")
shell("detector-after", "dumpsys", "time_detector")
observe("host-sync-after", ["timedatectl", "show", "-p", "NTPSynchronized", "-p", "NTP"])
