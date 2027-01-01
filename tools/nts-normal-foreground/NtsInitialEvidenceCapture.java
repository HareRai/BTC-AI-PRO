package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.function.BooleanSupplier;
import java.security.MessageDigest;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Dormant bounded native observation orchestration for the approved independent
 * clock research. No UI or strategy/worker integration; no order, profile,
 * publication or replay-as-live. Caller must own original foreground quota
 * lock/cooldown; Gate must be the actual packed observation-only WebView.
 */
final class NtsInitialEvidenceCapture {
    private static final String[] PERIODS={"1w","1d","4h","1h","30m","15m","5m","1m"};
    private static final long[] STEPS={604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L,60000L};
    private static final String[] ORDER={"1w","1w","1d","1d","4h","4h","1h","1h","30m","30m","15m","15m","5m","5m","contracts","premiumIndex","fundingRate","1m","1m"};
    private final NtsStreamingProvider provider;
    private final Gate gate;
    private final RollingGate rollingGate;
    private NtsFixedSessionStudy fixed;
    private final BooleanSupplier originalOwner;
    private final java.util.function.Consumer<PublicObservationSocket> rememberSocket;
    private final ClosedPairPolicy.Clock clock=new ClosedPairPolicy.Clock(){
        public long wall(){return System.currentTimeMillis();}
        public long elapsed(){return SystemClock.elapsedRealtime();}
        public void sleep(long ms)throws InterruptedException{Thread.sleep(ms);}
    };
    private PublicObservationSocket socket;
    private long start,deadline,session;
    private int attempts;
    private boolean aborted,used;
    private String refusal="not started";
    /** Only the owning actual pane's private WebView implementation may
     * implement this. It must not set live readiness or invoke risk worker. */
    interface Gate {
        String observe(String envelope,long deadline)throws Exception;
        void rateLimit(long now,long cooldownMs);
    }
    /** Additional callback for separately named isolated rolling lab only.
     * The same original socket remains owned by this method until callback
     * completes; no second initial read, never an executable publication. */
    interface RollingGate extends Gate {
        boolean continueSameConnection(Handoff evidence)throws Exception;
    }
    private NtsStreamingProvider.PriorProofResearch exactFullPriorResearch;
    static final class Handoff {
        final PublicObservationSocket transport;
        final LiveFrameBuffer.Snapshot initial;
        final List<RestClockLedger.Entry> initialReads;
        final NtsStreamingProvider.PriorProofResearch initialPriorResearch;
        final RollingRequestPacer pacer;
        final NtsFixedSessionStudy fixed;
        final NtsStreamingProvider source;
        final ClosedPairPolicy.Clock clock;
        final BooleanSupplier active;
        Handoff(PublicObservationSocket transport,LiveFrameBuffer.Snapshot initial,List<RestClockLedger.Entry> initialReads,
                RollingRequestPacer pacer,NtsFixedSessionStudy fixed,NtsStreamingProvider source,
                ClosedPairPolicy.Clock clock,BooleanSupplier active,NtsStreamingProvider.PriorProofResearch prior){
            this.transport=transport;this.initial=initial;this.initialReads=java.util.Collections.unmodifiableList(new ArrayList<>(initialReads));
            this.pacer=pacer;this.fixed=fixed;this.source=source;this.clock=clock;this.active=active;this.initialPriorResearch=prior;
        }
    }
    static final class Result {
        final boolean conditionalBothEndpoints;
        final int reads;
        final String reason,rawEnvelope;
        Result(boolean ok,int reads,String reason,String envelope){
            this.conditionalBothEndpoints=ok;this.reads=reads;this.reason=reason;this.rawEnvelope=envelope;
        }
    }
    NtsInitialEvidenceCapture(NtsStreamingProvider p,Gate g,BooleanSupplier owner){
        this(p,g,owner,null);
    }
    NtsInitialEvidenceCapture(NtsStreamingProvider p,Gate g,BooleanSupplier owner,java.util.function.Consumer<PublicObservationSocket> rememberSocket){
        if(p==null||g==null||owner==null)throw new IllegalArgumentException("missing owner");
        provider=p;gate=g;originalOwner=owner;rollingGate=g instanceof RollingGate?(RollingGate)g:null;
        this.rememberSocket=rememberSocket;
    }
    private boolean owner(){return !aborted&&!Thread.currentThread().isInterrupted()&&originalOwner.getAsBoolean();}
    private boolean active(){return owner()&&clock.elapsed()<deadline&&socket!=null&&socket.currentSession()==session&&socket.readyForReads()&&provider.current()!=null;}
    /** Before market acquisition, wait using existing source only. No
     * call to the market, no clock modification, no extended initial budget.
     * The preflight window is separately bounded; it is not a retry. */
    static boolean awaitOpening(NtsStreamingProvider provider,BooleanSupplier owner)throws InterruptedException{
        long originWall=System.currentTimeMillis(),originElapsed=SystemClock.elapsedRealtime();
        long until=originElapsed+60000L;
        while(owner.getAsBoolean()&&!Thread.currentThread().isInterrupted()){
            long w=System.currentTimeMillis(),e=SystemClock.elapsedRealtime();
            if(e>=until||e<originElapsed||w<originWall||Math.abs((w-originWall)-(e-originElapsed))>10L||
                ClosedPairPolicy.PUBLIC_QUOTA.remaining(e)>0L||provider.current()==null)return false;
            NtsTimeLedger.Bounds b=provider.external(w,e);
            if(b==null)return false;
            long wait=NtsInitialMinuteWindow.openingDelay(w,b.low,b.high);
            if(wait<0L)return false;
            long window=Math.max(ClosedPairPolicy.liveWindowDelay(w),
                    Math.max(ClosedPairPolicy.liveWindowDelay(b.low),ClosedPairPolicy.liveWindowDelay(b.high)));
            if(wait==0L&&window==0L&&boundary(w,300000L,0)==boundary(b.low,300000L,0)&&
                    boundary(w,300000L,0)==boundary(b.high,300000L,0))return true;
            long delay=Math.max(wait,window);
            if(delay<=0L||delay>=until-e)return false;
            Thread.sleep(Math.min(delay,100L));
        }
        return false;
    }
    private static long boundary(long t,long step,long offset){return Math.floorDiv(t-offset,step)*step+offset;}
    private static long step(String period){for(int i=0;i<PERIODS.length;i++)if(PERIODS[i].equals(period))return STEPS[i];return 0L;}
    private boolean validWindow(long wall,long elapsed){
        NtsTimeLedger.Bounds b=provider.external(wall,elapsed);
        return b!=null&&ClosedPairPolicy.liveWindowDelay(wall)==0L&&ClosedPairPolicy.liveWindowDelay(b.low)==0L&&
            ClosedPairPolicy.liveWindowDelay(b.high)==0L&&boundary(wall,300000L,0)==boundary(b.low,300000L,0)&&
            boundary(wall,300000L,0)==boundary(b.high,300000L,0);
    }
    private NtsTimeLedger.Bounds boundsAt(long wall,long elapsed){
        return fixed==null?provider.external(wall,elapsed):provider.rollingExternal(fixed,session,wall,elapsed);
    }
    private boolean exact(String label,long wanted,long wall,long elapsed){
        return exactAt(label,wanted,wall,boundsAt(wall,elapsed));
    }
    private boolean exactAt(String label,long wanted,long wall,NtsTimeLedger.Bounds b){
        if(b==null)return false;
        long t=step(label);
        if(t==0L)return Arrays.asList(PublicRiskReader.INPUTS).contains(label);
        long offset="1w".equals(label)?345600000L:0L;
        return boundary(wall,t,offset)==wanted&&boundary(b.low,t,offset)==wanted&&boundary(b.high,t,offset)==wanted;
    }
    /** Wait only BEFORE the last original pair is anchored, with the
     * existing socket, fixed reference, pacing and 95s initial budget.
     * The original exact request, response and full snapshot gates remain
     * unchanged; if time ran out we fail rather than retry. */
    private boolean awaitInitialMinutePair()throws InterruptedException{
        while(active()){
            long wall=clock.wall(),elapsed=clock.elapsed();
            NtsTimeLedger.Bounds b=boundsAt(wall,elapsed);
            if(b==null)return false;
            long wait=NtsInitialMinuteWindow.delay(wall,b.low,b.high);
            // Two original pacing gaps plus the existing full handoff
            // reserve must still fit. This is a scheduling minimum, not
            // guaranteed HTTP time; exact old deadline still enforced.
            if(wait<0L||wait+2L*(ClosedPairPolicy.REQUEST_GAP_MS+(fixed==null?0L:fixed.independentWidth()))+15000L>=deadline-elapsed)return false;
            if(wait==0L)return true;
            clock.sleep(Math.min(wait,100L));
        }
        return false;
    }
    private ClosedPairPolicy.Failure abort(ClosedPairPolicy.Reason reason,String message){
        aborted=true;refusal=message;return new ClosedPairPolicy.Failure(reason);
    }
    private static String boundaryDiagnostic(String label,long end,long wall,long elapsed,NtsTimeLedger.Bounds b){
        return "period="+label+" wanted="+end+" rawWall="+wall+" rawElapsed="+elapsed+
            (b==null?" reference=unavailable":" low="+b.low+" high="+b.high);
    }
    private RollingRequestPacer.Call guard(RollingRequestPacer pace,String label,long end){
        final RollingRequestPacer.Call real=pace.call(deadline,this::active);
        return new RollingRequestPacer.Call(){
            private RollingRequestPacer.Stamp issued;
            public RollingRequestPacer.Stamp begin()throws ClosedPairPolicy.Failure{
                if(!active()||attempts>=19||!ORDER[attempts].equals(label))throw abort(ClosedPairPolicy.Reason.CANCELLED,"original read count/order/owner");
                ClosedPairPolicy.PUBLIC_QUOTA.requireReady(clock.elapsed());
                RollingRequestPacer.Stamp stamp=real.begin();
                NtsTimeLedger.Bounds b=boundsAt(stamp.wall(),stamp.elapsed());
                if(!exactAt(label,end,stamp.wall(),b))throw abort(ClosedPairPolicy.Reason.BOUNDARY,
                    "raw and independent request boundary/reference disagree "+boundaryDiagnostic(label,end,stamp.wall(),stamp.elapsed(),b));
                attempts++;issued=stamp;return stamp;
            }
            public void received(RollingRequestPacer.Stamp s,long wall,long elapsed)throws ClosedPairPolicy.Failure{
                NtsTimeLedger.Bounds b=s==issued&&active()?boundsAt(wall,elapsed):null;
                if(s!=issued||!active()||!exactAt(label,end,wall,b))throw abort(ClosedPairPolicy.Reason.BOUNDARY,
                    "raw and independent response boundary/reference disagree "+boundaryDiagnostic(label,end,wall,elapsed,b));
                real.received(s,wall,elapsed);
            }
        };
    }
    private JSONObject read(RollingRequestPacer pace,String label,long end)throws ClosedPairPolicy.Failure{
        try{
            return step(label)>0?ClosedBarReader.readCandles(label,end,guard(pace,label,end)):
                PublicRiskReader.read(label,end,guard(pace,label,end));
        }catch(ClosedPairPolicy.Failure e){
            // Never perform a replacement pair in this fixed 19-read experiment.
            aborted=true;if("not started".equals(refusal))refusal=e.reason.name();
            if(e.reason==ClosedPairPolicy.Reason.RATE_LIMIT)gate.rateLimit(clock.elapsed(),e.cooldownMs);
            throw e;
        }
    }
    private static JSONObject packet(LiveFrameBuffer.Snapshot s,JSONObject risks)throws Exception{
        JSONArray frames=new JSONArray();
        for(LiveFrameBuffer.Frame f:s.frames)frames.put(new JSONObject().put("wall",f.wall).put("elapsed",f.elapsed).put("raw",f.raw));
        return new JSONObject().put("session",s.session).put("startWall",s.startWall).put("startElapsed",s.startElapsed)
            .put("wall",s.wall).put("elapsed",s.elapsed).put("frames",frames).put("riskInputs",risks)
            .put("admissionMode",PublicObservationSocket.DUAL_MODE);
    }
    private static long number(JSONObject o,String name)throws Exception{
        Object x=o.get(name);if(!(x instanceof Long)&&!(x instanceof Integer))throw new IllegalArgumentException("not integer");return ((Number)x).longValue();
    }
    private static void addPage(ArrayList<NtsTimeLedger.Point> points,JSONObject page)throws Exception{
        points.add(new NtsTimeLedger.Point(number(page,"requested"),number(page,"requestedElapsed")));
        points.add(new NtsTimeLedger.Point(number(page,"received"),number(page,"receivedElapsed")));
    }
    private static List<NtsTimeLedger.Point> rawPoints(LiveFrameBuffer.Snapshot s,JSONObject risks,JSONObject periods)throws Exception{
        ArrayList<NtsTimeLedger.Point> points=new ArrayList<>();
        points.add(new NtsTimeLedger.Point(s.startWall,s.startElapsed));
        points.add(new NtsTimeLedger.Point(s.wall,s.elapsed));
        for(LiveFrameBuffer.Frame f:s.frames)points.add(new NtsTimeLedger.Point(f.wall,f.elapsed));
        if(periods!=null){
            for(String name:PERIODS){
                if("1m".equals(name))for(String r:PublicRiskReader.INPUTS)addPage(points,risks.getJSONObject(r));
                JSONArray p=periods.getJSONArray(name);if(p.length()!=2)throw new IllegalArgumentException("missing pair");
                addPage(points,p.getJSONObject(0));addPage(points,p.getJSONObject(1));
            }
        }
        points.sort(Comparator.comparingLong((NtsTimeLedger.Point p)->p.elapsed).thenComparingLong(p->p.wall));
        return points;
    }
    private static String sha(String input)throws Exception{
        byte[] bytes=MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8));
        StringBuilder b=new StringBuilder(64);for(byte x:bytes)b.append(String.format(java.util.Locale.ROOT,"%02x",x&255));return b.toString();
    }
    /** Native capture envelope: immutable raw coordinates, raw exchange values
     * and exact local reference proof. Untrusted JS never constructs it. */
    private String envelope(LiveFrameBuffer.Snapshot s,JSONObject risks,JSONObject periods,boolean full)throws Exception{
        if(!active()||s.session!=session)return null;
        String proof=fixed==null?provider.captureProof(rawPoints(s,risks,periods),session):provider.rollingProof(fixed,rawPoints(s,risks,periods),session);
        if(proof==null)return null;
        if(full&&fixed!=null){
            exactFullPriorResearch=provider.bindActualPriorResearch(fixed,session,proof);
            if(exactFullPriorResearch==null)return null;
        }
        String raw=new JSONObject().put("scope","nonpublishing-native-nts-market-v1")
            .put("phase",full?"full":"prefix").put("packet",packet(s,risks))
            .put("periods",periods==null?JSONObject.NULL:periods).put("proof",new JSONObject(proof)).toString();
        return raw.getBytes(StandardCharsets.UTF_8).length<=12*1024*1024?raw:null;
    }
    private boolean observe(String envelope,String phase,long until)throws Exception{
        if(envelope==null||!active()||clock.elapsed()>=until)return false;
        final String challenge=sha(envelope);
        String raw=gate.observe(envelope,until);
        if(raw==null||raw.length()>4096||!active()||clock.elapsed()>=until)return false;
        JSONObject reply=new JSONObject(raw);
        // Actual packed observer must hash exact native envelope, not return
        // any ready flag or strategy result, and tie it to explicit phase/session.
        return challenge.equals(reply.optString("sha256"))&&phase.equals(reply.optString("phase"))&&session==number(reply,"session")&&
            Boolean.FALSE.equals(reply.opt("ready"))&&Boolean.FALSE.equals(reply.opt("publish"))&&
            Boolean.FALSE.equals(reply.opt("utc_authority_established"))&&
            Boolean.TRUE.equals(reply.opt("prefix".equals(phase)?"prefix_ok":"conditional_both_endpoints_accept"))&&
            (rollingGate==null||"prefix".equals(phase)||Boolean.TRUE.equals(reply.opt("conditional_initial")));
    }
    private static long latestTrade(LiveFrameBuffer.Snapshot s)throws Exception{
        long latest=0L;
        // Scheduling hint only. Full original parser independently checks every
        // raw frame, including malformed/duplicate/out-of-order trade data.
        for(LiveFrameBuffer.Frame f:s.frames){
            if("Ping".equals(f.raw))continue;
            JSONObject o=new JSONObject(f.raw);
            if(!"BTC-USDT@trade".equals(o.optString("dataType")))continue;
            JSONArray rows=o.getJSONArray("data");
            for(int i=0;i<rows.length();i++){
                JSONObject r=rows.getJSONObject(i);
                if(!"BTC-USDT".equals(r.optString("s")))continue;
                latest=Math.max(latest,number(r,"T"));
            }
        }
        return latest;
    }
    private static RestClockLedger.Entry entry(String label,JSONObject value){return new RestClockLedger.Entry(label,value.opt("requested"),value.opt("received"),value.opt("requestedElapsed"),value.opt("receivedElapsed"),value.opt("end"));}
    private Result result(boolean ok,String reason,String envelope){return new Result(ok,attempts,reason,envelope);}
    Result run()throws InterruptedException{
        if(used)return result(false,"same session only",null);used=true;
        String lastEnvelope=null;
        try{
            if(!owner()||provider.current()==null||!validWindow(clock.wall(),clock.elapsed())||
                ClosedPairPolicy.PUBLIC_QUOTA.remaining(clock.elapsed())>0L)return result(false,"not a safe certified original window",null);
            long openingWall=clock.wall(),openingElapsed=clock.elapsed();
            NtsTimeLedger.Bounds opening=provider.external(openingWall,openingElapsed);
            if(opening==null||NtsInitialMinuteWindow.openingDelay(openingWall,opening.low,opening.high)!=0L)
                return result(false,"no safe initial acquisition opening",null);
            start=clock.elapsed();deadline=start+ClosedPairPolicy.LIVE_BUDGET_MS;
            socket=new PublicObservationSocket(true);
            if(rememberSocket!=null)rememberSocket.accept(socket);
            if(!owner())return result(false,"original owner revoked before socket start",null);
            socket.start();
            while(owner()&&provider.current()!=null&&!socket.isClosed()&&clock.elapsed()<Math.min(deadline,start+25000L)){
                long opened=socket.currentSession();
                if(rollingGate!=null&&opened!=0L&&fixed==null){
                    session=opened;
                    CaptureClockBracket.Point origin=socket.captureClockStart(session);
                    if(origin==null)return result(false,"native initial opening coordinate missing",null);
                    fixed=provider.openFixedStudy(session,origin.wall,origin.mono,20L);
                    if(fixed==null)return result(false,"predeclared fixed reference origin unavailable",null);
                }
                if(socket.readyForReads()){session=opened;break;}clock.sleep(100L);
            }
            if(!active()||session<=0L||rollingGate!=null&&fixed==null)return result(false,"original trade channel/heartbeat or fixed reference not ready",null);
            LiveFrameBuffer.Snapshot p=socket.snapshot(session);
            if(p==null)return result(false,"original prefix snapshot unavailable",null);
            JSONObject risks=new JSONObject(),periods=new JSONObject();
            lastEnvelope=envelope(p,risks,null,false);
            if(!observe(lastEnvelope,"prefix",Math.min(deadline,p.elapsed+6000L)))return result(false,"original independent endpoint prefix refused",lastEnvelope);
            // Use exact existing raw sampler + actual native readers and pacer.
            ClosedPairPolicy sampler=new ClosedPairPolicy(clock,deadline);
            RollingRequestPacer pace=new RollingRequestPacer(clock,fixed==null?0L:fixed.independentWidth());
            ArrayList<RestClockLedger.Entry> initialReads=new ArrayList<>();
            ClosedPairPolicy.Reader<JSONObject> reader=(label,end)->read(pace,label,end);
            long minuteEnd=0L;
            for(int i=0;i<PERIODS.length;i++){
                String name=PERIODS[i];
                if("1m".equals(name))for(String risk:PublicRiskReader.INPUTS){
                    ClosedPairPolicy.Result<JSONObject> r=sampler.readOne(risk,reader,this::active);
                    if(r.reason!=null||r.pages.size()!=1)return result(false,aborted?refusal:"risk read refused",lastEnvelope);
                    risks.put(risk,r.pages.get(0));initialReads.add(entry(risk,r.pages.get(0)));
                }
                if("1m".equals(name)&&!awaitInitialMinutePair())return result(false,"no safe initial minute pair window within original deadline",lastEnvelope);
                ClosedPairPolicy.Result<JSONObject> r=sampler.read(name,STEPS[i],"1w".equals(name)?345600000L:0L,reader,this::active);
                if(r.reason!=null||r.pages.size()!=2)return result(false,aborted?refusal:"closed pair refused",lastEnvelope);
                JSONArray pair=new JSONArray();for(JSONObject row:r.pages){pair.put(row);initialReads.add(entry(name,row));}periods.put(name,pair);
                if("1m".equals(name))minuteEnd=number(r.pages.get(0),"end");
            }
            if(attempts!=19||sampler.attempts()!=19||!active())return result(false,"no exact original 19-read capture",lastEnvelope);
            // The existing 3s opportunity is bounded by original 95s deadline
            // with the existing 15s handoff reserve; no future quote fallback.
            long until=Math.min(deadline-15000L,clock.elapsed()+3000L);
            while(active()&&clock.elapsed()<until){
                LiveFrameBuffer.Snapshot s=socket.snapshot(session);
                if(s==null)break;
                NtsTimeLedger.Bounds b=fixed==null?provider.external(s.wall,s.elapsed):provider.rollingExternal(fixed,session,s.wall,s.elapsed);
                if(b==null)return result(false,"no certified capture point",lastEnvelope);
                if(exact("1m",minuteEnd,s.wall,s.elapsed)&&minuteEnd<=b.low&&b.high-minuteEnd<59900L&&
                    LiveFrameBuffer.freshWaitSlice(s.wall,s.elapsed,until,minuteEnd)>0L&&b.eventFresh(latestTrade(s),10000L)){
                    lastEnvelope=envelope(s,risks,periods,true);
                    boolean pass=observe(lastEnvelope,"full",Math.min(deadline,s.elapsed+15000L));
                    if(!pass||rollingGate==null)return result(pass,pass?"conditional original parser dual endpoints (no strategy)":"original independent endpoint capture refused",lastEnvelope);
                    // The exact original native initial handoff and frame
                    // identity check; neither old packet nor a reconstructed
                    // transcript can activate rolling on a new socket.
                    if(clock.elapsed()>=deadline||!active()||!socket.continueAfterVerifiedInitial(s,deadline))
                        return result(false,"original same-connection handoff refused",lastEnvelope);
                    final long currentSession=s.session;
                    BooleanSupplier rollingActive=()->owner()&&socket.currentSession()==currentSession&&
                        socket.readyForReads()&&provider.current()!=null;
                    boolean continuous=rollingGate.continueSameConnection(new Handoff(socket,s,initialReads,pace,fixed,provider,clock,rollingActive,exactFullPriorResearch));
                    return result(continuous,continuous?"same-connection dual rolling research completed; no publication":"same-connection rolling research refused",lastEnvelope);
                }
                clock.sleep(100L);
            }
            return result(false,"no independently fresh exact snapshot",lastEnvelope);
        }catch(InterruptedException e){throw e;}
        catch(Exception e){return result(false,"native evidence refused: "+e.getClass().getSimpleName(),lastEnvelope);}
        finally{aborted=true;if(socket!=null)socket.close();}
    }
}
