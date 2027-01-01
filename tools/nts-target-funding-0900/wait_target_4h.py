"""Host scheduling only: never used as UTC authority for market admission."""
import json,pathlib,sys,time
T=1798848000000  # 2027-01-02 00:00 UTC / 2027-01-02 09:00 JST, declared BEFORE observations
LAUNCH=T-295000
MAX_WAIT=30*60000

def wait(path):
    start=int(time.time()*1000);mono=time.monotonic_ns()//1000000
    if not -1000<=LAUNCH-start<=MAX_WAIT:raise ValueError('host readiness missed bounded target window')
    while True:
        w=int(time.time()*1000);m=time.monotonic_ns()//1000000
        if m<mono or abs((w-start)-(m-mono))>1000:raise ValueError('host schedule clock changed')
        if w>=LAUNCH:break
        time.sleep(min((LAUNCH-w)/1000,0.2))
    if w>LAUNCH+2000:raise ValueError('host target launch missed')
    result={'target':T,'scheduled_launch':LAUNCH,'actual_host_launch':w,'start_wall':start,'wait_elapsed':m-mono,'scope':'host schedule only','ready':False,'publish':False}
    pathlib.Path(path).write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
if __name__=='__main__':wait(sys.argv[1])
