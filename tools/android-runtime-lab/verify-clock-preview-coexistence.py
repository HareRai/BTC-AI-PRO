"""Full offline app coexistence rehearsal: no live market or strategy release."""
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APK_DIR, EVIDENCE = map(Path, sys.argv[1:])
EVIDENCE.mkdir(parents=True, exist_ok=True)
OLD = "com.btcaipro.app.previewstable"
NEW = "com.btcaipro.app.previewhistory"
PKG = OLD


def adb(*args, timeout=30):
    return subprocess.check_output(["adb", *args], text=True, timeout=timeout).replace("\r", "")


def screenshot(name):
    (EVIDENCE / f"{name}.png").write_bytes(subprocess.check_output(["adb", "exec-out", "screencap", "-p"], timeout=20))


def ui():
    adb("shell", "uiautomator", "dump", "/sdcard/btc-preview-ui.xml", timeout=20)
    xml = adb("shell", "cat", "/sdcard/btc-preview-ui.xml")
    return ET.fromstring(xml), xml


def locate(root, label):
    nodes = [x for x in root.iter("node") if x.get("text") == label or x.get("content-desc") == label]
    if not nodes:
        return None
    parents = {c: p for p in root.iter() for c in p}
    node = nodes[0]
    for _ in range(5):
        if node.get("checkable") == "true" or node.get("clickable") == "true":
            return node
        if node not in parents:
            break
        node = parents[node]
    return nodes[0]


def wait_node(label, *, checked=None, timeout=80):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            root, xml = ui()
            last = xml
            n = locate(root, label)
            if n is not None and (checked is None or (n.get("checked") == "true") == checked):
                return n, xml
        except (subprocess.SubprocessError, ET.ParseError):
            pass
        time.sleep(2)
    if last:
        (EVIDENCE / "failure-ui.xml").write_text(last)
    screenshot("failure")
    raise AssertionError(f"UI did not show {label!r} with expected state {checked!r}")


def tap(n):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.attrib["bounds"]))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))


def launch_settings():
    adb("shell", "am", "force-stop", PKG)
    adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1")
    n, _ = wait_node("设置")
    tap(n)
    return wait_node("跟随系统")


def package_state():
    raw = adb("shell", "dumpsys", "package", PKG)
    result = {}
    for field, regex in {
        "versionCode": r"\bversionCode=(\d+)",
        "firstInstallTime": r"\bfirstInstallTime=([^\n]+)",
        "uid": r"\b(?:userId|appId)=(\d+)",
    }.items():
        found = re.search(regex, raw)
        assert found, field
        result[field] = found.group(1).strip()
    assert adb("shell", "pm", "list", "packages", PKG).splitlines() == [f"package:{PKG}"]
    launchers = adb("shell", "cmd", "package", "query-activities", "--brief", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-p", PKG)
    assert len([line for line in launchers.splitlines() if line.strip().startswith(PKG + "/")]) == 1, launchers
    return result


def install(version):
    flags = []
    result = adb("install", *flags, str(APK_DIR / f"disposable-preview-{version}.apk"), timeout=180)
    assert "Success" in result, result
    state = package_state()
    assert state["versionCode"] == str(version), state
    return state


first = install(13)
launch_settings()
_, initial = wait_node("跟随系统", checked=True)
(EVIDENCE / "initial.xml").write_text(initial)
node, _ = wait_node("深色")
tap(node)
_, selected = wait_node("深色", checked=True)
(EVIDENCE / "selected.xml").write_text(selected)
screenshot("before-upgrade")
# Reopen before update; prove preference reached persistent Android storage.
launch_settings()
wait_node("深色", checked=True)
PKG=NEW
second=install(14)
assert first["uid"]!=second["uid"],(first,second)
launch_settings()
_, fresh=wait_node("跟随系统",checked=True)
(EVIDENCE/"new-default.xml").write_text(fresh)
screenshot("new-independent")
PKG=OLD
after=package_state()
assert after==first,(first,after)
launch_settings()
_,old_ui=wait_node("深色",checked=True)
(EVIDENCE/"old-unchanged.xml").write_text(old_ui)
screenshot("old-unchanged")
PKG=NEW
assert package_state()==second
report={"scope":"Full x86_64 emulator, offline, separate packages (not an upgrade)", "old_package":OLD,
        "new_package":NEW,"old_before":first,"old_after":after,"new":second,
        "old_unchanged":True,"independent_uid":True,"one_launcher_each":True,
        "old_dark_preference_survived":True,"new_default_preference":True,"strategy_published":False}
(EVIDENCE/"result.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
