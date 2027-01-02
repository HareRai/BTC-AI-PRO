"""Bounded disposable-emulator boot/root verification. Never used by the app.

A root command's exit status is not a root receipt: adbd can close the
transport while restarting. Only actual stable shell observations on the
same live emulator permit the offline firewall setup.
"""
import json
import os
import subprocess
import sys
import time

SERIAL = "emulator-5554"
SAMPLE_GAP = 2.0
STABLE = 3
MAX_ROOT_REQUESTS = 2
PROBE = (
    "echo qemu=$(getprop ro.kernel.qemu); "
    "echo bootqemu=$(getprop ro.boot.qemu); "
    "echo boot=$(getprop sys.boot_completed); "
    "echo uid=$(id -u); cmd package path android"
)


def shell_observation(body):
    rows = body.replace("\r", "").strip().splitlines()
    if len(rows) < 5 or rows[0] != "qemu=1" and rows[1] != "bootqemu=1":
        return None
    if rows[2] != "boot=1" or rows[3] not in ("uid=0", "uid=2000"):
        return None
    if not any(row.startswith("package:/") for row in rows[4:]):
        return None
    return int(rows[3].split("=")[1])


def verify(stage, command, alive, emit, *, now=time.monotonic, sleep=time.sleep):
    if stage not in ("boot", "root"):
        raise ValueError("invalid startup stage")
    deadline = now() + (270 if stage == "boot" else 90)
    last_uid, consecutive, attempts = None, 0, 0
    def log(event, **fields):
        emit(dict(stage=stage, event=event, remaining_ms=max(0, int((deadline-now())*1000)), **fields))
    def call(args):
        remaining = deadline - now()
        if remaining <= 0:
            return 124, "", "deadline"
        return command(args, min(5.0, remaining))
    while now() < deadline:
        if not alive():
            log("emulator_exited")
            return False
        rc, state, err = call(["get-state"])
        uid = None
        if rc == 0 and state.strip() == "device":
            rc, body, err = call(["shell", PROBE])
            if rc == 0:
                uid = shell_observation(body)
            log("shell_probe", rc=rc, stdout=body[:1200], stderr=err[:1200], uid=uid)
        else:
            log("transport_probe", rc=rc, stdout=state[:1200], stderr=err[:1200])
        if uid is None:
            consecutive, last_uid = 0, None
        else:
            consecutive = consecutive + 1 if uid == last_uid else 1
            last_uid = uid
        if now() >= deadline or not alive():
            break
        if consecutive >= STABLE:
            if stage == "boot" or uid == 0:
                log("verified", uid=uid, consecutive=consecutive, root_requests=attempts)
                return True
            if attempts >= MAX_ROOT_REQUESTS:
                log("root_not_proven", root_requests=attempts)
                return False
            # Only on the explicitly selected running emulator with a real
            # booted package service and shell UID. Do not retry arbitrary
            # devices or assume success after an error response.
            attempts += 1
            rc, body, err = call(["root"])
            log("root_request", attempt=attempts, rc=rc, stdout=body[:1200], stderr=err[:1200])
            if "cannot run as root" in (body + err).lower():
                log("root_unsupported")
                return False
            consecutive, last_uid = 0, None
        sleep(min(SAMPLE_GAP, max(0.0, deadline-now())))
    log("startup_deadline_or_exit", root_requests=attempts)
    return False


def main():
    adb, stage, raw_pid = sys.argv[1:]
    pid = int(raw_pid)
    if pid <= 1:
        raise ValueError("invalid emulator pid")
    if os.environ.get("ANDROID_SERIAL") != SERIAL:
        raise ValueError("unexpected disposable emulator serial")
    def command(args, limit):
        try:
            r = subprocess.run([adb, "-s", SERIAL, *args], capture_output=True, text=True, timeout=limit)
            return r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            return 124, "", "command timeout"
        except OSError:
            return 125, "", "command unavailable"
    def alive():
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    def emit(event):
        print(json.dumps(event, ensure_ascii=True, allow_nan=False), flush=True)
    sys.exit(0 if verify(stage, command, alive, emit) else 1)


if __name__ == "__main__":
    main()
