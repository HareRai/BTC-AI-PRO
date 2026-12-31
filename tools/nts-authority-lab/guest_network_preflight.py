"""Disposable Android guest shell route readiness before one NTS attempt.
No real phone, no market, no packet probe: observe system state and local
routing only. Never treat an enabled-radio command as evidence of connection.
"""
import json, re, subprocess, sys, time

SERIAL='emulator-5554'
TARGET='162.159.200.1' # predeclared official Cloudflare IPv4 KE target


def observe(connectivity,route):
    match=re.search(r'(?im)^\s*Active default network:\s*(\d+)\s*$',connectivity)
    if not match:return None
    net=match.group(1)
    # Android dumpsys emits one NetworkAgentInfo line containing network ID
    # and capabilities. Refuse ambiguous output instead of accepting another
    # network's VALIDATED token. Some releases use network{n} or Network(n).
    lines=[line for line in connectivity.splitlines() if 'NetworkAgentInfo' in line and
           re.search(r'(?i)(?:network\{|network\(|network\[|netId[:=]\s*|\bnetwork=)'+net+r'(?:[}\])\s,]|$)',line)]
    if len(lines)!=1 or not re.search(r'(?<![A-Z_])VALIDATED(?![A-Z_])',lines[0]) or not re.search(r'(?<![A-Z_])INTERNET(?![A-Z_])',lines[0]):return None
    line=route.strip().splitlines()
    # Actual Android ip route get may append a single unindented/indented
    # cache annotation on a second line (possibly with numeric MTU). Only that exact bounded grammar is allowed.
    if not line or (len(line)>1 and (len(line)!=2 or not re.fullmatch(r'cache(?: mtu [0-9]{1,5})?',line[1].strip()))) or 'unreachable' in line[0].lower() or 'prohibit' in line[0].lower():return None
    r=re.search(r'^'+re.escape(TARGET)+r'\b.*\bdev\s+([\w.-]+)\b.*\bsrc\s+(\d+\.\d+\.\d+\.\d+)\b',line[0])
    if not r or r.group(1)=='lo':return None
    iface=re.search(r'InterfaceName:\s*([\w.-]+)',lines[0])
    if iface is None or iface.group(1)!=r.group(1):return None
    return (net,r.group(1),r.group(2))


def main(adb):
    def cmd(*args):
        try:
            p=subprocess.run([adb,'-s',SERIAL,'shell',*args],capture_output=True,text=True,timeout=5)
            return p.returncode,p.stdout,p.stderr
        except (subprocess.TimeoutExpired,OSError): return 124,'','command unavailable or timeout'
    end=time.monotonic()+45;stable=None;since=0
    while time.monotonic()<end:
        a,c,ae=cmd('dumpsys','connectivity');b,r,be=cmd('ip','-4','route','get',TARGET)
        stamp=time.monotonic();state=observe(c,r) if a==b==0 else None
        print(json.dumps({'observed_at_monotonic':stamp,'default_validated_route':state,'connectivity_rc':a,'route_rc':b,'route':r[:2000],'connectivity':c[:100000],'stderr':(ae+be)[:2000]},ensure_ascii=True),flush=True)
        if state is not None:
            if state!=stable:stable,since=state,stamp
            elif stamp-since>=10 and stamp<end:return 0
        else:stable=None
        time.sleep(min(2,max(0,end-time.monotonic())))
    print(json.dumps({'refusal':'no stable validated default route before single NTS attempt','ready':False,'publish':False}),flush=True);return 1

if __name__=='__main__':sys.exit(main(sys.argv[1]))
