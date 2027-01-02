"""Full offline v15→v16 update and v13 coexistence proof; no live market."""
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
    # uiautomator can exit zero while reporting "could not get idle state".
    # Never read the previous package's XML or use its coordinates as fresh state.
    path = "/sdcard/btc-preview-ui.xml"
    adb("shell", "rm", "-f", path)
    response = adb("shell", "uiautomator", "dump", path, timeout=20)
    if "dumped to:" not in response or "ERROR" in response:
        raise ET.ParseError(response.strip())
    xml = adb("shell", "cat", path)
    root = ET.fromstring(xml)
    if not any(n.get("package") == PKG for n in root.iter("node")):
        raise ET.ParseError("unexpected foreground package")
    return root, xml


def locate(root, label):
    nodes = [x for x in root.iter("node") if x.get("package") == PKG and (x.get("text") == label or x.get("content-desc") == label)]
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
    conn=adb("shell","dumpsys","connectivity")
    # Keep exact state from each launch, especially a real offline failure.
    with (EVIDENCE / "offline-launch-checks.txt").open("a", encoding="utf-8") as log:
        log.write(f"{time.time():.3f} {PKG} " + "\n".join(line for line in conn.splitlines() if line.startswith("Active default network:")) + "\n")
    if not re.search(r"^Active default network: (?:none|null)\s*$",conn,re.I|re.M):
        (EVIDENCE / "offline-launch-failure.txt").write_text(conn)
        raise AssertionError("offline network not proven")
    assert adb("shell","settings","get","global","airplane_mode_on").strip()=="1","airplane mode not proven"
    for pkg in (OLD, NEW):
        if f"package:{pkg}" in adb("shell","pm","list","packages",pkg).splitlines():
            adb("shell", "am", "force-stop", pkg)
    candidates = adb("shell", "cmd", "package", "resolve-activity", "--brief",
                     "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", PKG)
    launcher = next(x.strip() for x in candidates.splitlines() if x.strip().startswith(PKG + "/"))
    started = adb("shell", "am", "start", "-W", "-n", launcher)
    assert "Status: ok" in started, started
    # The live home screen can continuously redraw, so UIAutomator can fail
    # its idle wait. Navigate using the verified bottom-right fixed tab in this
    # portrait emulator (same layout as the captured prior failure screenshot).
    # This is navigation only: all settings assertions MUST come from fresh XML.
    end=time.monotonic()+20
    while time.monotonic()<end:
        resumed=adb("shell","dumpsys","activity","activities")
        if any(PKG+"/" in line for line in resumed.splitlines()
               if "mResumedActivity" in line or "topResumedActivity" in line):
            break
        time.sleep(0.5)
    else:
        raise AssertionError("app not resumed: "+PKG)
    time.sleep(6)
    display=adb("shell","wm","size")
    size=re.findall(r"(?:Physical|Override) size: (\d+)x(\d+)",display)
    assert size,display
    w,h=map(int,size[-1]);assert h>w,(w,h)
    # Prior actual screenshot and fresh settings tree verified the tab at
    # (293,608) in 320x640. Require the same emulator aspect ratio.
    assert 1.8<=h/w<=2.2,(w,h)
    screenshot("launch-"+("old" if PKG==OLD else "new"))
    adb("shell","input","tap",str(round(w*293/320)),str(round(h*608/640)))
    return wait_node("跟随系统",timeout=90)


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


def install(version,upgrade=False):
    flags = ["-r"] if upgrade else []
    result = adb("install", *flags, str(APK_DIR / f"disposable-preview-{version}.apk"), timeout=180)
    assert "Success" in result, result
    state = package_state()
    assert state["versionCode"] == str(version), state
    return state


def dark(name):
    launch_settings()
    node,_=wait_node("深色")
    tap(node)
    _,xml=wait_node("深色",checked=True)
    (EVIDENCE/(name+".xml")).write_text(xml)
    screenshot(name)
    return xml

PKG=OLD
old=install(13)
dark("old-v13-selected")
PKG=NEW
v15=install(15)
assert old["uid"]!=v15["uid"],(old,v15)
launch_settings()
_,initial=wait_node("跟随系统",checked=True)
(EVIDENCE/"v15-default.xml").write_text(initial)
dark("v15-selected")
launch_settings()
wait_node("深色",checked=True)
v16=install(16,upgrade=True)
assert v15["uid"]==v16["uid"] and v15["firstInstallTime"]==v16["firstInstallTime"],(v15,v16)
launch_settings()
_,retained=wait_node("深色",checked=True)
(EVIDENCE/"v16-upgraded.xml").write_text(retained)
screenshot("v16-upgraded")
PKG=OLD
assert package_state()==old
launch_settings()
_,retained_old=wait_node("深色",checked=True)
(EVIDENCE/"v13-unchanged.xml").write_text(retained_old)
screenshot("v13-unchanged")
PKG=NEW
assert package_state()==v16
report={"scope":"Full x86_64 emulator, offline, v15→v16 update and v13 coexistence", 
        "old_package":OLD,"new_package":NEW,"v13":old,"v15":v15,"v16":v16,
        "v13_unchanged":True,"v15_to_v16_same_uid":True,"v15_to_v16_same_first_install":True,
        "v13_dark_preference_survived":True,"v15_preference_survived_upgrade":True,
        "one_launcher_each":True,"strategy_published":False}
(EVIDENCE/"result.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
