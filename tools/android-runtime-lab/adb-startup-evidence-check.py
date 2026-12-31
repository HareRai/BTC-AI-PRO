"""Synthetic transport state-machine tests; not device acceptance."""
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location("startup",Path(__file__).with_name("adb-startup-evidence.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def obs(uid=2000, qemu=True, boot=True, package=True):
    return f"qemu={int(qemu)}\nbootqemu={int(qemu)}\nboot={int(boot)}\nuid={uid}\n"+(
        "package:/system/framework/framework-res.apk\n" if package else "Error: package service missing\n")


def test(label, stage, probes, roots, expect, expected_requests, alive_until=1000):
    clock=[0.0]
    events=[]
    seen=[]
    def sleep(n):
        clock[0]+=n
    def command(args, limit):
        assert 0<limit<=5
        if args==["root"]:
            seen.append(args)
            return roots.pop(0) if roots else (0,"restarting adbd as root","")
        if args==["get-state"]:
            x=probes[0] if probes else None
            if x is None:
                if probes:probes.pop(0)
                return 1,"","error: device offline"
            return 0,"device",""
        assert args==["shell",m.PROBE]
        return 0,probes.pop(0) if probes else "",""
    result=m.verify(stage,command,lambda:clock[0]<alive_until,events.append,now=lambda:clock[0],sleep=sleep)
    assert result is expect,(label,events)
    assert len(seen)==expected_requests,(label,seen)
    assert clock[0]<=(270 if stage=="boot" else 90),(label,clock)
    if expect:
        assert events[-1]["event"]=="verified" and events[-1]["consecutive"]>=3
        if stage=="root":assert events[-1]["uid"]==0
    print("PASS",label)


test("boot waits for consecutive real package service", "boot",
     [obs(boot=False),None,obs(package=False),obs(),obs(),obs()],[],True,0)
test("root closed then daemon reconnects as root","root",
     [obs()]*3+[None,None]+[obs(0)]*3,[(1,"","unable to connect for root: closed")],True,1)
test("root closed without transition; one bounded retry","root",
     [obs()]*3+[None]+[obs()]*3+[None]+[obs(0)]*3,[(1,"","closed"),(0,"restarting adbd as root","")],True,2)
test("root response success without root is not evidence","root",
     [obs()]*9,[(0,"restarting adbd as root","")]*2,False,2)
test("already root still requires stable probe","root",
     [obs(0),None,obs(0),obs(0),obs(0)],[],True,0)
test("never root a non-emulator","root",
     [obs(qemu=False)]*50,[],False,0)
test("never root incomplete boot or package service","root",
     [obs(boot=False),obs(package=False)]*25,[],False,0)
test("dead emulator aborts even if root response closed","root",
     [obs()]*3+[None]*5,[(1,"","closed")],False,1,alive_until=5)
test("root unsupported fails rather than bypassing","root",
     [obs()]*3,[(0,"adbd cannot run as root in production builds","")],False,1)
test("timeout remains failure even if root request claimed success","root",
     [obs()]*3+[None]*50,[(0,"restarting adbd as root","")],False,1)
print("10 startup policy checks passed (synthetic only)")
