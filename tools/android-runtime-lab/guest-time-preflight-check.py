"""Synthetic command-boundary checks only; no real time or market acceptance."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

SCRIPT = str(Path(__file__).with_name("guest-time-preflight.py"))

def check(auto, help_text, refresh, expected, help_rc=0):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        assert 0 < kwargs["timeout"] <= 12
        out = ""
        rc = 0
        if args[-3:] == ["get", "global", "auto_time"]:
            out = auto
        elif args[-1] == "help":
            out = help_text
            rc = help_rc
        elif args[-1] == "force_refresh":
            if refresh == "timeout":
                raise TimeoutExpired(args, 12)
            out = refresh
        return CompletedProcess(args, rc, out, "")
    with patch.dict(os.environ, {"ANDROID_SERIAL":"emulator-5554"}), \
         patch.object(sys, "argv", [SCRIPT, "adb"]), \
         patch("subprocess.run", side_effect=run), \
         contextlib.redirect_stdout(io.StringIO()) as stdout:
        runpy.run_path(SCRIPT, run_name="__main__")
    rows = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert sum(c[-1] == "force_refresh" for c in calls) == expected
    assert all(not any(z in c for z in ("set", "put", "date", "clear_time", "set_server_config")) for c in calls)
    assert all(c[1:3] == ["-s", "emulator-5554"] for c in calls if c[0] == "adb")
    assert rows[-1]["phase"] == "host-sync-after"
    row = next(r for r in rows if r["phase"] == "os-network-refresh")
    if expected:
        assert row.get("error") == "TimeoutExpired" if refresh == "timeout" else row["stdout"] == refresh
    else:
        assert "skipped" in row

HELP="Network Time Update Service (network_time_update_service) commands:\n  help\n  force_refresh\n"
for case in [("1", HELP, "true", 1), ("1", HELP, "false", 1),
             ("1", HELP, "timeout", 1), ("0", HELP, "true", 0),
             ("1", "help only", "true", 0), ("1", HELP, "true", 1, 255),
             ("1", "not canonical\nforce_refresh", "true", 0, 255),
             ("1", HELP, "true", 0, 1)]:
    check(*case)

with patch.dict(os.environ, {"ANDROID_SERIAL":"physical-device"}), \
     patch.object(sys, "argv", [SCRIPT, "adb"]), patch("subprocess.run") as run:
    try:
        runpy.run_path(SCRIPT, run_name="__main__")
    except SystemExit:
        pass
    else:
        raise AssertionError("non-AVD target accepted")
    run.assert_not_called()
print("9/9 preflight synthetic command checks passed (not UTC or online evidence)")
