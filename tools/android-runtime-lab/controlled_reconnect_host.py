"""Actual network fault for a disposable CI emulator only, never a user device.
Trigger once after the instrumented original completed decision marker.
"""
import json,os,subprocess,sys,time,pathlib,signal
adb=sys.argv[1];out=pathlib.Path(sys.argv[2]);events=out/'host-network-cut.jsonl'
assert os.environ.get('ANDROID_SERIAL')=='emulator-5554'
def event(**kw):
    with events.open('a') as f:f.write(json.dumps(dict(host_wall_ns=time.time_ns(),host_monotonic_ns=time.monotonic_ns(),**kw))+'\n')
def command(*args):
    r=subprocess.run([adb,'-s','emulator-5554',*args],capture_output=True,text=True,timeout=8)
    event(command=list(args),returncode=r.returncode)
    if r.returncode:raise RuntimeError('emulator network command refused')
def interrupt(*_):raise SystemExit(124)
signal.signal(signal.SIGTERM,interrupt)
identity=subprocess.run([adb,'-s','emulator-5554','shell','getprop','ro.kernel.qemu'],capture_output=True,text=True,timeout=5,check=True)
assert identity.stdout.strip()=='1','not disposable emulator'
p=subprocess.Popen([adb,'-s','emulator-5554','shell','am','instrument','-w','org.btcaipro.ntsrollinglab/.NtsControlledReconnectInstrumentation'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
cut=False;restored=False
try:
    with (out/'market-online.txt').open('w') as f:
        for line in p.stdout:
            f.write(line);f.flush();print(line,end='',flush=True)
            if 'NTS_RECONNECT_CUT_READY' in line:
                if cut:raise RuntimeError('duplicate actual cut')
                cut=True;event(event='actual_cut_command')
                command('shell','svc','data','disable')
                command('shell','svc','wifi','disable')
                time.sleep(12)
                command('shell','svc','wifi','enable')
                command('shell','svc','data','enable')
                restored=True;event(event='network_reenabled')
    rc=p.wait(timeout=10)
    if rc or not cut or not restored:raise RuntimeError('actual controlled fault incomplete')
finally:
    if cut and not restored:
        for args in (('shell','svc','wifi','enable'),('shell','svc','data','enable')):
            try:command(*args)
            except Exception:pass
    if p.poll() is None:p.terminate()
