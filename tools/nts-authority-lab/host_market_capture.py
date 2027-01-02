"""Bounded Linux simultaneous real NTS/market acquisition study, NO live app.
User-authorized public BingX BTC-USDT analysis only. No account credentials,
no paid API, no risk profile, no strategy, no publication, no history rewrite.
One market socket and max 19 REST reads under original 95s/3.5s budget.
Independent Cloudflare NTS proof uses one KE + nine preplanned >=16s requests.
"""
import json, os, pathlib, subprocess, sys, threading, time
from interval_study import require
from projection_study import Receipt,Point,build_hull
from receipt_replay import replay
from series_replay import replay_series
from market_projection_study import prefix,assess
from app.market import STEPS
from phase8_dual_live_soak import Socket,PublicReader
from closed_authority_online import wall,mono
import httpx


def clock_mapping():
    a=time.monotonic_ns();b=time.clock_gettime_ns(time.CLOCK_BOOTTIME);c=time.monotonic_ns()
    require(0<=c-a<=2_000_000,'clock mapping measurement too wide')
    return {'mono_before_ns':a,'boot_ns':b,'mono_after_ns':c,'offset_ms':(b-(a+c)//2)//1_000_000}


class Source:
    def __init__(self,exe,out):
        self.mapping=clock_mapping();self.exe=exe;self.out=out;self.refs=[];self.gen=None;self.tls_ok=False;self.rows=[];self.error=None;self.lock=threading.Lock();self.done=threading.Event();self.process=None
    def start(self):
        self.process=subprocess.Popen([str(self.exe),'--capture-series'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        self.thread=threading.Thread(target=self.consume,daemon=True);self.thread.start()
    def consume(self):
        try:
            with (self.out/'nts-raw.jsonl').open('x') as f:
                for text in self.process.stdout:
                    f.write(text);f.flush();r=json.loads(text);self.rows.append(text)
                    k=r.get('kind')
                    if k=='start':
                        require(r.get('os')=='linux' and r.get('host')=='time.cloudflare.com' and r.get('count')==9 and len(r.get('generation',''))==32,'source start scope');self.gen=r['generation']
                    if k=='tls':
                        require(len(self.rows)==2 and self.gen is not None and not self.tls_ok and r.get('verified') is True and r.get('alpn')=='ntske/1' and r.get('server')==r.get('dial_target')=='time.cloudflare.com:4460','TLS evidence')
                        self.tls_ok=True
                    if k=='authenticated_sample':
                        a=json.loads(self.rows[-2]);index=len(self.refs);require(self.tls_ok and len(self.rows)==4+2*index and r.get('index')==a.get('index')==index and a.get('kind')=='attempt' and a.get('generation')==r.get('generation')==self.gen and all(a[k]==r[k] for k in ('m0_ns','w0_ns','boot0_ns')),'source receipt lineage')
                        q=replay(r);cv=clock_mapping();require(abs(cv['offset_ms']-self.mapping['offset_ms'])<=2,'boot/mono suspended')
                        require(abs((r['boot1_ns']-r['boot0_ns'])-(r['m1_ns']-r['m0_ns']))<=5_000_000,'source boot discontinuity')
                        m=r['boot1_ns']//1_000_000-self.mapping['offset_ms'];w=r['w1_ns']//1_000_000
                        v=Receipt(self.gen,r['uid_sha256'],m,w,q['low_epoch_ms']-3,q['high_epoch_ms']+3)
                        with self.lock:
                            require(v.uid not in {p.uid for p in self.refs},'replayed uid')
                            if self.refs:
                                prior=json.loads(self.rows[-3]);require(r['m0_ns']-prior['m1_ns']>=max(16_000_000_000,prior['poll_ns']) and
                                abs((r['boot0_ns']-prior['boot0_ns'])-(r['m0_ns']-prior['m0_ns']))<=5_000_000,'source poll/suspend')
                                a0,b0=self.refs[-1].at(v.elapsed);require(max(a0,v.low)<=min(b0,v.high),'source renewal conflict')
                            self.refs.append(v)
                    elif 'stage' in r:raise ValueError('time source refusal')
            require(self.process.wait(timeout=5)==0 and len(self.refs)==9,'source series incomplete')
            proof=replay_series(''.join(self.rows),'linux',expected_count=9)
            (self.out/'nts-conditional.json').write_text(json.dumps(proof,indent=2))
        except Exception as e:
            with self.lock:self.error=str(e)[:160]
        finally:self.done.set()
    def snapshot(self):
        with self.lock:
            require(self.error is None,'reference failure');return list(self.refs),self.gen
    def certified_now(self):
        require(abs(clock_mapping()['offset_ms']-self.mapping['offset_ms'])<=2,'boot map changed')
        refs,g=self.snapshot();return build_hull([Point(wall(),mono())],refs,g)
    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=3)


class GuardedReader(PublicReader):
    def __init__(self,client,path,source):super().__init__(client,path);self.source=source
    def pace(self,deadline):
        super().pace(deadline);self.source.certified_now()


def main(exe,out_dir):
    out=pathlib.Path(out_dir);out.mkdir(exist_ok=False)
    target=pathlib.Path(exe).resolve();require(target.is_file(),'missing isolated probe')
    # Pre-plan warmup before opening market socket; no increased market window.
    phase=wall()%300000
    if phase<2000:time.sleep((2000-phase)/1000)
    elif phase>150000:time.sleep((302000-phase)/1000)
    source=Source(target,out);socket=None;reader=None
    verdict={'scope':'actual Linux independent nonpublishing capture research','ready':False,'publish':False,'utc_authority_established':False,'market_attempted':False}
    try:
        source.start();warm_end=mono()+60000
        while True:
            refs,g=source.snapshot()
            if len(refs)>=3:source.certified_now();break
            require(mono()<warm_end and not source.done.is_set(),'reference warmup failed');time.sleep(.1)
        require(2000<=wall()%300000<195000,'no safe original 95s market window')
        (out/'clock-mapping.json').write_text(json.dumps(source.mapping,indent=2))
        socket=Socket(out/'wire.jsonl');socket.thread.start();verdict['market_attempted']=True
        require(socket.started.wait(10) and socket.start is not None,'connect bound')
        deadline=socket.start[1]+95000
        while True:
            source.certified_now();p=socket.snapshot('initial')
            if p['frames']:
                refs,g=source.snapshot();pr=prefix(p,refs,g)
                if pr['prefix_ok']:break
                if not pr.get('pending'):
                    (out/'prefix.json').write_text(json.dumps({'packet':p,'result':pr},ensure_ascii=False))
                    raise ValueError('conditional prefix refused: '+str(pr.get('reason',pr.get('endpoint_reasons')))[:100])
            if mono()>=min(deadline,socket.start[1]+25000):
                if p['frames']:(out/'prefix.json').write_text(json.dumps({'packet':p,'result':pr},ensure_ascii=False))
                raise ValueError('prefix deadline')
            time.sleep(.1)
        (out/'prefix.json').write_text(json.dumps({'packet':p,'result':pr},ensure_ascii=False))
        with httpx.Client(timeout=8,follow_redirects=False) as client:
            reader=GuardedReader(client,out/'rest.jsonl',source);periods={};risk={}
            for name in reversed(tuple(STEPS)):
                if name=='1m':
                    for k in ('contracts','premiumIndex','fundingRate'):risk[k]=reader.read(k,None,deadline)
                periods[name]=reader.pair(name,deadline)
            p=socket.snapshot('initial',riskInputs=risk);require(p['elapsed']<deadline,'original deadline')
            (out/'raw-capture.json').write_text(json.dumps({'packet':p,'periods':periods},ensure_ascii=False))
            refs,g=source.snapshot();first=assess(p,periods,refs,g);verdict['capture']=first;verdict['market_reads']=reader.seq
            require(reader.seq==19,'market read count');require(first['conditional_both_endpoints_accept'],'conditional market replay refused')
        socket.stop.set();socket.thread.join(timeout=4)
        require(source.done.wait(75),'fixed source series deadline');refs,g=source.snapshot();require(len(refs)==9,'source series incomplete')
        final=assess(p,periods,refs,g);require(first==final,'later source evidence changed prior proof')
        verdict['conditional_capture_proof_pass']=True
    except Exception as e:verdict['failure']=type(e).__name__+': '+str(e)[:160]
    finally:
        source.stop()
        if socket:socket.stop.set();socket.thread.join(timeout=4)
        if reader:verdict['market_reads']=reader.seq
        verdict['reference_samples_retained']=len(source.refs);(out/'result.json').write_text(json.dumps(verdict,ensure_ascii=False,indent=2));print(json.dumps(verdict,ensure_ascii=False))
    return 0 if verdict.get('conditional_capture_proof_pass') is True else 1
if __name__=='__main__':sys.exit(main(sys.argv[1],sys.argv[2]))
