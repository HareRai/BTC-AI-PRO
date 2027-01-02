"""Isolated rolling-study worker, never the shipping runtime. Original risk
engine runs in two immutable conditional coordinate views with a deliberately
synthetic local profile; only bounded state and diagnostics leave worker."""
from interval_study import require,integer,epoch,mono
from projection_study import Point
from reference_clock import frame_points,projected,packet_span
from live_replay import check_live_prefix
from dual_continuous_study import DualContinuousStudy,initial_envelope,ObservedInterval
from rolling_reference_chain import RollingReferenceChain
from prior_point_envelope import PriorPointEnvelope
from prior_dual_guard import PriorDualStudy,CrossFrameLedger
from web_monotonic_mapping_study import Sample,calibrate_many,prior_worker_elapsed,verify_worker_callback

SETTINGS={"capital":"20000","risk":"1","cap":"150","min_rr":"1",
          "notional":"30000","leverage":"2","fee":"0.05","slip":"0.02",
          "funding":"0.01","max_rank":"98","max_active":2,"minutes":15,
          "shares":[50,30,20],"enabled":["趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"]}
PROOF_KEYS={'kind','marketSession','generation','network','capturedWall','capturedElapsed','firstIndex','acceptedCount','attemptPending','rows','os','fixed','ready','publish'}

class RollingWorkerStudy:
    def __init__(self,*,exact_closed_cache=True):
        require(type(exact_closed_cache) is bool,"explicit exact cache mode")
        self.exact_closed_cache=exact_closed_cache
        self.chain=None;self.env=None;self.refs=None;self.dual=None;self.mapping=None;self.prefix=False;self.closed=False
        self.pending=None;self.last_serial=0;self.dynamic=None
    def fail(self,reason):
        self.closed=True
        if self.chain:self.chain.revoke()
        if self.dual:self.dual.close(reason)
        return {'reason':str(reason)[:180],'ready':False,'publish':False,'utc_authority_established':False,'refused':True}
    def calibrate(self,rows,context):
        require(not self.closed and self.pending is None,'unconfirmed worker callback')
        self.mapping=calibrate_many([Sample(**r) for r in rows],context)
        return {'calibrated':True,'ready':False,'publish':False}
    def proof(self,proof,session,cutoff,budget):
        if self.dynamic is not None:self.env=self.dynamic.fixed
        require(type(proof) is dict and set(proof)==PROOF_KEYS and proof['kind']=='native-nts-fixed-rolling-research-v1' and
                proof['marketSession']==session and proof['ready'] is False and proof['publish'] is False and
                type(proof['attemptPending']) is bool and integer(proof['firstIndex']) and integer(proof['acceptedCount']) and
                proof['acceptedCount']==proof['firstIndex']+len(proof['os']),'native fixed source proof shape')
        cw,cm=proof['capturedWall'],proof['capturedElapsed']
        require(epoch(cw) and mono(cm) and 0<=cw-cutoff.wall<=budget and 0<=cm-cutoff.elapsed<=budget and
                abs((cw-cutoff.wall)-(cm-cutoff.elapsed))<=10,'native reference cutoff')
        if self.chain is None:self.chain=RollingReferenceChain(session)
        refs=self.chain.accept(session,proof['firstIndex'],proof['rows'],proof['os'])
        require(refs is not None and proof['generation']==self.chain.generation and proof['network']==self.chain.network and
                cm>=refs[-1].delivered and cw>=refs[-1].delivered_wall,'native source identity')
        f=proof['fixed'];require(set(f)=={'originWall','originElapsed','low','high'},'fixed origin shape')
        if self.env is None:
            o=Point(f['originWall'],f['originElapsed'])
            prior=[r for r in refs if r.available(o)]
            self.env=initial_envelope(self.chain.generation,session,o,prior,20)
        require(session==self.env.session and f=={'originWall':self.env.origin.wall,'originElapsed':self.env.origin.elapsed,
            'low':self.env.low,'high':self.env.high},'immutable predeclared origin mismatch')
        self.env.verify(session,[Point(cw,cm)],refs);self.refs=refs
        if self.dynamic is None:self.dynamic=PriorPointEnvelope(self.env)
        self.env=self.dynamic
        return Point(cw,cm)
    def initial(self,envelope):
        require(not self.closed and self.dual is None and type(envelope) is dict and set(envelope)=={'scope','phase','packet','periods','proof'} and
                envelope['scope']=='nonpublishing-native-nts-market-v1','initial envelope')
        packet,periods,phase=envelope['packet'],envelope['periods'],envelope['phase']
        w,m,ew,em=packet_span(packet);cutoff=Point(ew,em)
        self.proof(envelope['proof'],packet['session'],cutoff,6000 if phase=='prefix' else 15000)
        require((w,m)==(self.env.origin.wall,self.env.origin.elapsed),'native start identity')
        if phase=='prefix':
            require(not self.prefix and periods is None and packet.get('riskInputs') in ({},None),'prefix scope')
            points=[Point(w,m),cutoff,*[Point(f['wall'],f['elapsed']) for f in packet['frames']]]
            self.env.verify(packet['session'],sorted(points,key=lambda x:(x.elapsed,x.wall)),self.refs)
            frame_points(packet,self.env)
            CrossFrameLedger(self.env).check(packet)
            results=[check_live_prefix(projected(packet,None,self.env,i)[0]) for i in (0,1)]
            require(all(x.get('prefix_ok') is True and x.get('publish') is False for x in results),'original prefix refusal')
            self.prefix=True;return {'prefix_ok':True,'ready':False,'publish':False,'utc_authority_established':False}
        require(phase=='full' and self.prefix,'exact prefix before full')
        self.dual=PriorDualStudy(self.env,exact_closed_cache=self.exact_closed_cache)
        v=self.dual.start(packet,periods,SETTINGS,self.refs)
        require(v.get('conditional_initial') is True,'dual original initial refusal')
        return dict(v,conditional_both_endpoints_accept=True,utc_authority_established=False)
    def evaluate(self,mode,serial,data,web):
        require(not self.closed and self.dual is not None and self.dual.active and self.mapping is not None and
                self.pending is None and integer(serial) and serial==self.last_serial+1,'worker serial')
        require(set(web)=={'context','perf','wall','before','wall_before'},'actual worker coordinates')
        prior=prior_worker_elapsed(self.mapping,web['context'],web['perf'],web['wall'],web['before'],web['wall_before'])
        p=ObservedInterval(web['wall'],prior[0]//1000,(prior[1]+999)//1000)
        if mode=='step':
            require(set(data)=={'packet','proof'},'bounded delta')
            packet=data['packet'];cutoff=Point(packet['wall'],packet['elapsed'])
            c=self.proof(data['proof'],packet['session'],cutoff,2000)
            require(web['before']>=c.elapsed*1000 and web['wall_before']>=c.wall,'proof after worker dispatch')
            r=self.dual.step(packet,p,self.refs)
        else:
            require(data=={} and mode in ('prepare','finalize'),'unknown worker mode')
            r=getattr(self.dual,mode)(p,self.refs)
        require(self.dual.active and r.get('publish') is False and r.get('ready') is False,'dual original state revoked')
        self.pending=(serial,dict(web),prior);self.last_serial=serial
        return dict(r,prior_elapsed_us=list(prior),serial=serial,next_frame=self.dual.next,utc_authority_established=False)
    def callback(self,serial,after,wall_after):
        require(self.pending is not None and serial==self.pending[0],'native callback identity')
        _,w,prior=self.pending
        verify_worker_callback(self.mapping,w['context'],w['perf'],w['wall'],w['before'],after,w['wall_before'],wall_after,prior)
        self.pending=None
        return {'callback_verified':True,'ready':False,'publish':False}


def dispatch_raw(study,mode,raw,metadata):
    """Exact raw native JSON must enter Python before any numeric parsing.
    Epoch nanoseconds in authenticated receipts exceed JavaScript's safe
    integer domain. Parsing and reserializing that envelope in JS destroys
    exact source proof. Metadata is separately bounded native/worker timing
    and contains no source receipt. Never reconstruct lost nanoseconds."""
    try:
        require(type(raw) is str and len(raw)<=12*1024*1024 and type(metadata) is dict,'raw worker envelope')
        if mode=='probe':raise ValueError('probe belongs to worker clock')
        data=__import__('json').loads(raw)
        if mode=='calibrate':
            require(set(metadata)=={'context'},'calibration metadata')
            return study.calibrate(data,metadata['context'])
        if mode=='initial':
            require(metadata=={},'initial envelope metadata')
            r=study.initial(data)
            return dict(r,phase=data['phase'],session=data['packet']['session'])
        if mode in ('step','prepare','finalize'):
            require(type(data) is dict and set(data)=={'serial','data'},'exact worker action envelope')
            return study.evaluate(mode,data['serial'],data['data'],metadata)
        if mode=='callback':
            require(metadata=={} and type(data) is dict and set(data)=={'serial','after','wall_after'},'exact callback envelope')
            return study.callback(data['serial'],data['after'],data['wall_after'])
        raise ValueError('unknown raw worker action')
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError) as e:
        # Preserve the precise bounded refusal code rather than truncating
        # the top of a Pyodide traceback. Never expose a private candidate.
        reason=str(e)[:160] if type(e) is ValueError else type(e).__name__
        return study.fail(reason)
