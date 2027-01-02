package expo.modules.btclocalanalysis;

import java.util.*;
import java.util.concurrent.*;
import org.json.*;
import android.os.SystemClock;
import android.content.Context;
import java.util.function.BooleanSupplier;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Normal foreground rolling driver. The original private pane lease, not
 * a research callback or instrumentation, owns the source and exact socket.
 * No public raw trace or strategy publication; only a bounded frozen view. */
final class NtsForegroundRolling {
    enum End { STOPPED, FIXED_ESCAPE, WIRE_ENDED, TERMINAL }
    interface Display {
        void status(String fixed);
        void frozen(String text,BooleanSupplier fresh);
        void rateLimit(long now,long delay);
    }
    private final NtsInitialEvidenceCapture.Handoff h;
    private final ClosedAnalysisPane.NtsForegroundLease lease;
    private final NtsProductWorkerChannelResearch actualWorker;
    private final int ownerGeneration,ownerJob,profileRevision;
    private final String selectedRisk;
    private final NtsProductEpochFenceResearch fence=new NtsProductEpochFenceResearch();
    private final NtsProductEpochFenceResearch.Epoch epoch;
    private final LocalStrategyJournal actualJournal;
    private final Display display;
    private final NtsNormalEvidenceRecorder audit;
    private final String socketOwner=UUID.randomUUID().toString();
    private final long openedElapsed;
    private int steps;
    private final Set<Long> auditedMinutes=new TreeSet<>();
    private final long session;
    private final RollingPublicReader reader;
    private final ExecutorService rest=Executors.newSingleThreadExecutor();
    private long lastDecision=Long.MIN_VALUE;
    private int decisionCount;
    private volatile long serial;
    private long lastWall,lastElapsed,lastCalibrated,lastUpper;
    private volatile RollingFrameBuffer.Batch mostRecent;
    private NtsTimeLedger.Bounds batchBounds;
    private volatile boolean minuteAgrees,finished;
    private boolean frozenAvailable;private volatile boolean rateDenied;
    private long firstCurrentElapsed=-1L;
    private volatile NtsStreamingProvider.PriorProofResearch exactNativePrior;
    private NtsWorkerMappingResearch.Mapping exactWorkerMapping;
    private final Map<NtsTimeLedger.Point,NtsPrivatePairAdapterResearch.Stamp> restStampMap=new HashMap<>();
    private long[] finalObservedResearch,prepareObservedResearch;
    // Only original reader coordinates, after original full/rolling worker acceptance.
    private static long integer(Object o){
        need(o instanceof Integer||o instanceof Long,"native REST coordinate type");return ((Number)o).longValue();
    }
    private JSONObject stamp(NtsStreamingProvider.PriorProofResearch p,String label,String side,Object w,Object e)throws Exception{
        long wall=integer(w),elapsed=integer(e);
        need(h.active.getAsBoolean()&&restStampMap.size()<2048,"actual stamp owner or cap");
        long[] a=h.source.actualRestStampResearch(p,h.fixed,session,wall,elapsed);
        need(a!=null&&a.length==8&&a[0]==wall&&a[1]==elapsed,"actual sealed REST stamp refused");
        NtsTimeLedger.Point q=new NtsTimeLedger.Point(wall,elapsed);
        NtsPrivatePairAdapterResearch.Stamp v=new NtsPrivatePairAdapterResearch.Stamp(a[2],a[3]);
        // A repeated time is not a new original read, and cannot replace a prior stamp.
        need(restStampMap.putIfAbsent(q,v)==null,"duplicate native REST point");
        return new JSONObject().put("label",label).put("side",side).put("wall",wall).put("elapsed",elapsed)
            .put("low",a[2]).put("high",a[3]).put("firstIndex",a[4]).put("acceptedCount",a[5])
            .put("capturedWall",a[6]).put("capturedElapsed",a[7]);
    }
    private JSONArray initialStamps()throws Exception{
        need(h.initialPriorResearch!=null&&h.initialReads.size()==19,"actual original full seal missing");
        JSONArray out=new JSONArray();
        for(RestClockLedger.Entry e:h.initialReads){
            out.put(stamp(h.initialPriorResearch,e.label,"request",e.requested,e.requestedElapsed));
            out.put(stamp(h.initialPriorResearch,e.label,"receive",e.received,e.receivedElapsed));
        }
        return out;
    }
    private void stampPage(JSONArray out,String label,JSONObject e)throws Exception{
        out.put(stamp(exactNativePrior,label,"request",e.get("requested"),e.get("requestedElapsed")));
        out.put(stamp(exactNativePrior,label,"receive",e.get("received"),e.get("receivedElapsed")));
    }
    private JSONArray rollingStamps(JSONObject data)throws Exception{
        JSONArray out=new JSONArray(),updates=data.getJSONObject("packet").getJSONArray("updates");
        for(int i=0;i<updates.length();i++){
            JSONObject u=updates.getJSONObject(i);String label=u.getString("name");
            if("risk".equals(u.getString("kind")))stampPage(out,label,u.getJSONObject("value"));
            else{JSONArray pair=u.getJSONArray("pair");need(pair.length()==2,"actual rolling pair");
                for(int j=0;j<2;j++)stampPage(out,label,pair.getJSONObject(j));}
        }
        return out;
    }
    private volatile RollingFrameBuffer.Receipt lastCurrentAck;private long currentAckWall,currentAckElapsed,lastCallbackElapsed;
    private NtsForegroundRolling(NtsInitialEvidenceCapture.Handoff h,ClosedAnalysisPane.NtsForegroundLease lease,
            Context context,NtsProductWorkerChannelResearch worker,Display display,NtsNormalEvidenceRecorder audit)throws Exception{
        this.h=h;this.lease=lease;this.display=display;actualWorker=worker;this.audit=audit;openedElapsed=h.clock.elapsed();
        ownerGeneration=lease.generation;ownerJob=lease.job;profileRevision=lease.job;selectedRisk=lease.risk;
        need(context!=null&&"com.btcaipro.app.previewhistory".equals(context.getPackageName())&&
            worker!=null&&display!=null&&lease.active()&&h.active.getAsBoolean(),"original native foreground owner");
        epoch=fence.begin(lease,ownerGeneration,ownerJob,profileRevision,lease.active());
        need(epoch!=null&&fence.bind(epoch,h.source,h.transport,worker),"actual native epoch bind");
        session=h.initial.session;
        lastWall=h.initial.wall;lastElapsed=h.initial.elapsed;
        reader=new RollingPublicReader(h.clock,h.initial.startWall,h.initial.startElapsed,h.initialReads,h.active,h.pacer,(w,e)->{
            NtsTimeLedger.Bounds b=h.source.rollingExternal(h.fixed,session,w,e);
            return b==null?null:new long[]{b.low,b.high};
        });
        // Original journal may contain existing user records. No clearing,
        // empty requirement, test commit, or persistent publication.
        actualJournal=new LocalStrategyJournal(context);
    }
    static End run(NtsInitialEvidenceCapture.Handoff h,ClosedAnalysisPane.NtsForegroundLease lease,
            Context context,NtsProductWorkerChannelResearch worker,Display display,NtsNormalEvidenceRecorder audit)throws Exception{
        lease.rollingEntered();
        NtsForegroundRolling x=new NtsForegroundRolling(h,lease,context,worker,display,audit);
        End result=End.TERMINAL;
        try{
            JSONArray stamps=x.initialStamps();lease.initialConfirmed(h.initialReads.size());
            audit.record(new JSONObject().put("event","segment_open").put("socket",x.socketOwner)
                .put("session",x.session).put("startWall",h.initial.startWall).put("startElapsed",h.initial.startElapsed)
                .put("initialWall",h.initial.wall).put("initialElapsed",h.initial.elapsed)
                .put("handoffWall",h.clock.wall()).put("handoffElapsed",x.openedElapsed)
                .put("restStamps",stamps).put("restStampCount",x.restStampMap.size())
                .put("nativeEpochBound",true).put("ownerGeneration",x.ownerGeneration)
                .put("ownerJob",x.ownerJob).put("profileRevision",x.profileRevision)
                .put("ready",false).put("publish",false));
            try{x.loop();result=x.endCause();}
            catch(Exception failure){
                if(!lease.active())result=End.STOPPED;
                else if(x.qualifyActualEscape(failure))result=End.FIXED_ESCAPE;
                else result=x.endCause();
            }
        }finally{
            x.finished=true;
            // Only actual completed decisions; no generated gaps.
            try{audit.record(new JSONObject().put("event","rolling_end").put("kind",result.name())
                .put("completed_minutes",new JSONArray(x.auditedMinutes)).put("steps",x.steps)
                .put("duration_ms",h.clock.elapsed()-x.openedElapsed).put("same_socket",true)
                .put("ready",false).put("publish",false));}
            catch(Exception refused){/* independent replay will reject missing terminal record */}
            NtsProductEpochFenceResearch.Stop why=result==End.WIRE_ENDED?NtsProductEpochFenceResearch.Stop.WIRE_ENDED:
                result==End.FIXED_ESCAPE?NtsProductEpochFenceResearch.Stop.SOURCE_CAP:NtsProductEpochFenceResearch.Stop.OTHER;
            boolean revoked=x.fence.revoke(x.epoch,why)!=null;
            x.restStampMap.clear();x.finalObservedResearch=null;x.prepareObservedResearch=null;
            // Source and private worker are owned by outer original lease; it
            // must join/close both before releasing original global OWNER.
            x.h.transport.close();x.rest.shutdownNow();
            boolean interrupted=false;
            try{
                while(!x.rest.isTerminated()){
                    try{x.rest.awaitTermination(1L,TimeUnit.SECONDS);}
                    catch(InterruptedException e){interrupted=true;}
                }
            }finally{
                try{x.actualJournal.close();}
                finally{if(interrupted)Thread.currentThread().interrupt();}
            }
            if(!revoked)throw new IllegalStateException("native epoch revoke refused");
            lease.rollingJoined();
        }
        return result;
    }
    private End endCause(){
        if(!lease.active())return End.STOPPED;
        String reason=h.source.reason();
        boolean sourceHealthyOrNetwork="conditional reference available".equals(reason)||
            "network revoked".equals(reason)||"network lost".equals(reason)||"network generation changed".equals(reason)||
            "network capability revoked".equals(reason)||"network interface changed".equals(reason);
        if(!rateDenied&&sourceHealthyOrNetwork&&firstCurrentElapsed>=0L&&h.transport.networkEnded()&&!h.transport.volumeRegression()&&
                h.transport.timingFailure()==null)return End.WIRE_ENDED;
        return End.TERMINAL;
    }
    private boolean qualifyActualEscape(Exception failure)throws Exception{
        String reason=failure.getMessage();
        if(!("fixed batch cutoff".equals(reason)||"native source refused fixed rolling proof".equals(reason))||
                firstCurrentElapsed<0L||decisionCount<2||h.transport.networkEnded()||h.transport.volumeRegression()||h.transport.timingFailure()!=null)return false;
        JSONObject proof="fixed batch cutoff".equals(reason)?h.source.cutoffDiagnosticSnapshot():h.source.proofDiagnosticSnapshot();
        if(h.source.current()!=null)return false;
        if("fixed batch cutoff".equals(reason)&&proof.optBoolean("active",true))return false;
        if("native source refused fixed rolling proof".equals(reason)&&!"fixed reference escaped or raw point refused".equals(h.source.reason()))return false;
        JSONObject d=new JSONObject(proof.getString("denialEvidence"));
        String fixedReason=d.optString("fixedReason"),ledger=d.optString("ledgerReason");
        if(!"conditional reference available".equals(ledger))return false;
        java.util.regex.Matcher matcher=java.util.regex.Pattern.compile("(?:fixed enclosure escaped|verify hull escape) actual=\\[([0-9]+),([0-9]+)\\] fixed=\\[([0-9]+),([0-9]+)\\]").matcher(fixedReason);
        if(!matcher.matches())return false;
        long l=Long.parseLong(matcher.group(1)),u=Long.parseLong(matcher.group(2)),a=Long.parseLong(matcher.group(3)),b=Long.parseLong(matcher.group(4));
        if(l>u||a>b||l>=a&&u<=b)return false;
        audit.record(new JSONObject().put("event","source_turnover").put("kind","ACTUAL_FIXED_ESCAPE")
            .put("wall",h.clock.wall()).put("elapsed",h.clock.elapsed()).put("sourceRevoked",true)
            .put("fixedLow",a).put("fixedHigh",b).put("actualLow",l).put("actualHigh",u)
            .put("completed_minutes",new JSONArray(auditedMinutes)).put("ready",false).put("publish",false));
        return true;
    }
    private static void need(boolean b,String code){if(!b)throw new IllegalStateException(code);}
    private boolean active(){return !finished&&lease.active()&&h.active.getAsBoolean();}
    private static String sha(String value)throws Exception{
        StringBuilder s=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)))s.append(String.format(Locale.ROOT,"%02x",b&255));
        return s.toString();
    }
    private JSONObject request(String mode,String raw,long deadline)throws Exception{
        need(active()&&h.clock.elapsed()<deadline,"original research deadline or owner");
        JSONObject response=audit.call(actualWorker,mode,raw,deadline);
        need(response!=null&&h.clock.elapsed()<=deadline&&active(),"native worker response deadline");
        JSONObject r=response.getJSONObject("result");
        need(Boolean.FALSE.equals(r.opt("ready"))&&Boolean.FALSE.equals(r.opt("publish"))&&!r.optBoolean("refused"),"worker refused "+r.optString("reason").substring(0,Math.min(160,r.optString("reason").length())));
        return response;
    }
    private void calibrate()throws Exception{
        JSONArray samples=new JSONArray();String context=null;
        List<NtsWorkerMappingResearch.Sample> nativeSamples=new ArrayList<>();
        for(int i=0;i<16;i++){
            JSONObject e=request("probe","",h.clock.elapsed()+1000L),r=e.getJSONObject("result");
            String id=r.getString("context");
            if(context==null)context=id;else need(context.equals(id),"worker context changed");
            nativeSamples.add(new NtsWorkerMappingResearch.Sample(id,e.getLong("before_us"),e.getLong("after_us"),
                e.getLong("wall_before"),e.getLong("wall_after"),r.getLong("performance_us"),r.getLong("wall")));
            samples.put(new JSONObject().put("context",id).put("before",e.getLong("before_us")).put("after",e.getLong("after_us"))
                .put("wall_before",e.getLong("wall_before")).put("wall_after",e.getLong("wall_after"))
                .put("web_perf",r.getLong("performance_us")).put("web_wall",r.getLong("wall")));
            h.clock.sleep(75L);
        }
        exactWorkerMapping=NtsWorkerMappingResearch.calibrate(nativeSamples,context);
        need(exactWorkerMapping!=null,"independent actual native 16-probe mapping refused");
        JSONObject r=request("calibrate",samples.toString(),h.clock.elapsed()+1000L).getJSONObject("result");
        need(Boolean.TRUE.equals(r.opt("calibrated")),"actual prior worker calibration unavailable");
        lastCalibrated=h.clock.elapsed();
    }
    private static void pagePoints(List<NtsTimeLedger.Point> points,JSONObject p)throws Exception{
        points.add(new NtsTimeLedger.Point(p.getLong("requested"),p.getLong("requestedElapsed")));
        points.add(new NtsTimeLedger.Point(p.getLong("received"),p.getLong("receivedElapsed")));
    }
    private JSONObject delta(RollingFrameBuffer.Batch b,JSONObject u)throws Exception{
        ArrayList<NtsTimeLedger.Point> points=new ArrayList<>();
        points.add(new NtsTimeLedger.Point(lastWall,lastElapsed));
        points.add(new NtsTimeLedger.Point(b.wall,b.elapsed));
        JSONArray frames=new JSONArray(),updates=new JSONArray();
        for(LiveFrameBuffer.Frame f:b.frames){
            frames.put(new JSONObject().put("wall",f.wall).put("elapsed",f.elapsed).put("raw",f.raw));
            points.add(new NtsTimeLedger.Point(f.wall,f.elapsed));
        }
        if(u!=null){
            updates.put(u);String kind=u.getString("kind");
            if("risk".equals(kind))pagePoints(points,u.getJSONObject("value"));
            else if("period".equals(kind)){
                JSONArray p=u.getJSONArray("pair");need(p.length()==2,"original dual refresh");
                for(int i=0;i<2;i++)pagePoints(points,p.getJSONObject(i));
            }else throw new IllegalStateException("unknown original refresh");
        }
        points.sort(Comparator.comparingLong((NtsTimeLedger.Point p)->p.elapsed).thenComparingLong(p->p.wall));
        String proof=h.source.rollingProof(h.fixed,points,session);
        if(proof==null)audit.record(new JSONObject().put("event","source_proof_refused").put("session",session)
            .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("next",b.next())
            .put("diagnostic",h.source.proofDiagnosticSnapshot()).put("ready",false).put("publish",false));
        need(proof!=null,"native source refused fixed rolling proof");
        exactNativePrior=h.source.bindActualPriorResearch(h.fixed,session,proof);
        need(exactNativePrior!=null,"exact native prior proof binding refused");
        JSONObject packet=new JSONObject().put("session",b.session).put("startWall",b.startWall).put("startElapsed",b.startElapsed)
            .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("active",true).put("frames",frames).put("updates",updates)
            .put("admissionMode",PublicObservationSocket.DUAL_MODE);
        return new JSONObject().put("packet",packet).put("proof",new JSONObject(proof));
    }
    private JSONObject evaluate(String mode,JSONObject data,long deadline)throws Exception{
        // Do not make two overlapping uncertain observation intervals appear
        // chronologically ordered. Wait only within the existing deadline.
        while(SystemClock.elapsedRealtimeNanos()/1000L<lastUpper&&h.clock.elapsed()<deadline)h.clock.sleep(1L);
        long id=++serial;
        String raw=new JSONObject().put("serial",id).put("data",data).toString();
        JSONObject e=request(mode,raw,deadline),r=e.getJSONObject("result"),web=r.getJSONObject("web");
        need(id==r.getLong("serial")&&sha(raw).equals(r.getString("sha256"))&&web.getLong("before")==e.getLong("before_us")&&
            web.getLong("wall_before")==e.getLong("wall_before")&&web.getLong("wall")>=e.getLong("wall_before")&&
            web.getLong("wall")<=e.getLong("wall_after"),"exact worker receipt mismatch");
        JSONArray prior=r.getJSONArray("prior_elapsed_us");need(prior.length()==2&&prior.getLong(0)<=prior.getLong(1),"worker prior interval");
        need(NtsWorkerMappingResearch.verify(exactWorkerMapping,web.getString("context"),web.getLong("perf"),web.getLong("wall"),
            e.getLong("before_us"),e.getLong("after_us"),e.getLong("wall_before"),e.getLong("wall_after"),prior.getLong(0),prior.getLong(1)),
            "independent native original worker prior/callback mapping mismatch");
        lastUpper=((prior.getLong(1)+999L)/1000L)*1000L;
        JSONObject callback=new JSONObject().put("serial",id).put("after",e.getLong("after_us")).put("wall_after",e.getLong("wall_after"));
        JSONObject ack=request("callback",callback.toString(),deadline).getJSONObject("result");
        need(Boolean.TRUE.equals(ack.opt("callback_verified"))&&h.source.rollingProofCurrent(h.fixed,session),"native callback or reference revoked");
        long[] bound=h.source.priorActualCallbackResearch(exactNativePrior,session,mostRecent.wall,mostRecent.elapsed,
            e.getLong("before_us"),e.getLong("after_us"),e.getLong("wall_before"),e.getLong("wall_after"),web.getLong("wall"),prior.getLong(0),prior.getLong(1));
        need(bound!=null&&bound.length==10,"exact native as-of prior callback arithmetic refused");
        JSONArray stamps="step".equals(mode)?rollingStamps(data):new JSONArray();
        if("prepare".equals(mode))prepareObservedResearch=Boolean.TRUE.equals(r.opt("conditional_prepared"))
            ?new long[]{bound[8],bound[9]}:null;
        if("finalize".equals(mode)){
            finalObservedResearch=new long[]{bound[8],bound[9]};
            need(r.opt("frozen_available") instanceof Boolean,"exact bounded frozen availability");
            frozenAvailable=Boolean.TRUE.equals(r.opt("frozen_available"));
        }
        audit.record(new JSONObject().put("event","prior_slice_binding").put("serial",id).put("mode",mode)
            .put("firstIndex",bound[0]).put("acceptedCount",bound[1]).put("capturedWall",bound[2]).put("capturedElapsed",bound[3])
            .put("leftLow",bound[4]).put("leftHigh",bound[5]).put("rightLow",bound[6]).put("rightHigh",bound[7])
            .put("low",bound[8]).put("high",bound[9]).put("nativeMappingVerified",true)
            .put("restStamps",stamps).put("restStampCount",restStampMap.size()).put("ready",false).put("publish",false));
        lastCallbackElapsed=h.clock.elapsed();
        // Both raw and full independent bounds must agree on the exact
        // minute used by the original controller. Uncertain minute means
        // withhold, not relabel a decision as belonging to another minute.
        long l=Math.floorDiv(prior.getLong(0),1000L),u=Math.floorDiv(prior.getLong(1)+999L,1000L);
        long lo=batchBounds.low+l-mostRecent.elapsed,hi=batchBounds.high+u-mostRecent.elapsed;
        long minute=Math.floorDiv(mostRecent.wall,60000L);
        minuteAgrees=minute==Math.floorDiv(batchBounds.low,60000L)&&minute==Math.floorDiv(batchBounds.high,60000L)&&
            minute==Math.floorDiv(lo,60000L)&&minute==Math.floorDiv(hi,60000L)&&minute==Math.floorDiv(web.getLong("wall"),60000L);
        return r;
    }
    private void loop()throws Exception{
        calibrate();
        RollingForegroundController<JSONObject> c=new RollingForegroundController<>(new RollingForegroundController.Port<JSONObject>(){
            public boolean active(){return NtsForegroundRolling.this.active();}
            public long wall(){return h.clock.wall();}
            public long elapsed(){return h.clock.elapsed();}
            public void sleep(long ms)throws InterruptedException{h.clock.sleep(ms);}
            public RollingFrameBuffer.Batch checkpoint(){
                try{if(h.clock.elapsed()-lastCalibrated>=25000L)calibrate();}
                catch(Exception e){throw new IllegalStateException("prior calibration refresh refused",e);}
                return h.transport.rollingCheckpoint(session);
            }
            public RollingFrameBuffer.Receipt acknowledge(RollingFrameBuffer.Batch b,long next){return h.transport.acknowledgeRolling(b,next);}
            public boolean current(RollingFrameBuffer.Receipt r){
                boolean ok=active()&&minuteAgrees&&h.source.rollingProofCurrent(h.fixed,session)&&h.transport.currentRollingAcknowledgement(r,session);
                lastCurrentAck=ok?r:null;
                if(ok){currentAckWall=h.clock.wall();currentAckElapsed=h.clock.elapsed();}
                return ok;
            }
            public RollingForegroundController.Step step(RollingFrameBuffer.Batch b,JSONObject update,long deadline)throws Exception{
                // Invalidate earlier current token before a new original action.
                fence.record(epoch,serial+1L,null,null,null,false);
                mostRecent=b;
                batchBounds=h.source.rollingExternal(h.fixed,session,b.wall,b.elapsed);
                if(batchBounds==null)audit.record(new JSONObject().put("event","source_cutoff_refused").put("session",session)
                    .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("next",b.next())
                    .put("source",h.source.cutoffDiagnosticSnapshot()).put("ready",false).put("publish",false));
                need(batchBounds!=null,"fixed batch cutoff");
                JSONObject r=evaluate("step",delta(b,update),deadline);
                need(r.getLong("next_frame")==b.next(),"exact native sequence");
                lastWall=b.wall;lastElapsed=b.elapsed;
                JSONArray n=r.optJSONArray("needs");List<String> names=new ArrayList<>();
                Set<String> known=new HashSet<>(Arrays.asList("period:1m","period:5m","period:15m","period:30m","period:1h","period:4h","period:1d","period:1w","risk:contracts","risk:premiumIndex","risk:fundingRate"));
                need(n!=null&&n.length()<=11,"original refresh list");
                for(int i=0;i<n.length();i++){String x=n.getString(i);need(known.remove(x),"unknown duplicate refresh");names.add(x);}
                return new RollingForegroundController.Step(b.next(),Boolean.TRUE.equals(r.opt("conditional_current"))&&minuteAgrees,names);
            }
            public boolean prepare(long deadline)throws Exception{
                JSONObject r=evaluate("prepare",new JSONObject(),deadline);
                return minuteAgrees&&Boolean.TRUE.equals(r.opt("conditional_prepared"));
            }
            public RollingForegroundController.Decision finalizeDecision(RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long deadline)throws Exception{
                JSONObject r=evaluate("finalize",new JSONObject(),deadline);
                if(!minuteAgrees||!Boolean.TRUE.equals(r.opt("conditional_decision_completed")))return RollingForegroundController.Decision.INCOMPLETE;
                return Boolean.TRUE.equals(r.opt("conditional_candidate_agreement"))?RollingForegroundController.Decision.CANDIDATE:RollingForegroundController.Decision.WITHHELD;
            }
            public Future<JSONObject> refresh(String name){
                return rest.submit(()->{
                    try{return reader.refresh(name);}
                    catch(ClosedPairPolicy.Failure e){if(e.reason==ClosedPairPolicy.Reason.RATE_LIMIT){rateDenied=true;display.rateLimit(h.clock.elapsed(),e.cooldownMs);}throw e;}
                });
            }
            public void display(String state){
                // Do not overwrite a frozen result with a ready/current claim.
                display.status("checking".equals(state)?"正在独立核对行情；未发布策略。":"持续收盘分析核验中；未发布策略。");
            }
            public void trace(RollingFrameBuffer.Batch b,RollingForegroundController.Step step,RollingFrameBuffer.Receipt ack,
                    boolean current,boolean pending,boolean prepared,String action,String state){
                try{audit.record(new JSONObject().put("event","step").put("session",session).put("first",b.first)
                    .put("next",b.next()).put("wall",b.wall).put("elapsed",b.elapsed).put("accepted",ack.accepted)
                    .put("caught_up",ack.caughtUp).put("current",current).put("pending",pending).put("prepared",prepared)
                    .put("action",action).put("state",state).put("ready",false).put("publish",false));steps++;}
                catch(Exception refused){throw new IllegalStateException("actual passive audit refused");}
                if(firstCurrentElapsed<0L&&current){firstCurrentElapsed=b.elapsed;lease.firstCurrent(b.elapsed);}
            }
            public void completed(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long deadline){
                long minute=Math.floorDiv(b.wall,60000L);
                // Record the actual controller's current receipt after the
                // final original worker action. Never infer a second ack.
                need(lastCurrentAck==a&&minuteAgrees&&currentAckElapsed>=lastCallbackElapsed&&currentAckElapsed<=deadline,
                    "actual original final current receipt not proven");
                need(finalObservedResearch!=null&&finalObservedResearch.length==2&&restStampMap.size()>=38,
                    "actual native final observed REST map missing");
                need(minute>lastDecision,"duplicate or reversed actual minute");lastDecision=minute;decisionCount++;
                boolean candidate=d==RollingForegroundController.Decision.CANDIDATE;
                NtsStreamingProvider.PriorProofResearch proof=exactNativePrior;
                NtsProductEpochFenceResearch.Current token=fence.record(epoch,serial,b,a,proof,candidate);

                String rollback="NO_CANDIDATE";
                if(candidate){

                    need(token!=null,"actual final native current token missing");
                    java.util.function.BooleanSupplier fresh=()->active()&&h.clock.elapsed()<=deadline&&
                        mostRecent==b&&exactNativePrior==proof&&lastCurrentAck==a&&minuteAgrees&&
                        fence.owns(epoch,lease,ownerGeneration,ownerJob,profileRevision,h.source,h.transport,actualWorker)&&
                        fence.exact(token,epoch,b,a,proof)&&h.source.rollingProofCurrent(h.fixed,session)&&
                        h.transport.currentRollingAcknowledgement(a,session);
                    java.util.function.BiPredicate<Long,Long> rawTime=(at,marketTime)->
                        RollingDecisionGuard.current(b,h.clock.wall(),h.clock.elapsed(),at,marketTime,deadline);
                    need(fresh.getAsBoolean(),"actual final owner/source/current ACK stale");

                    NtsDualRollbackCoordinatorResearch.Verdict verdict=actualWorker.takeAndRehearseBound(
                        serial,session,profileRevision,ownerGeneration,deadline,selectedRisk,fence,token,
                        new HashSet<>(restStampMap.values()),new NtsPrivatePairAdapterResearch.Stamp(finalObservedResearch[0],finalObservedResearch[1]),
                        fresh,actualJournal,rawTime);
                    rollback=verdict.name();
                    need(verdict!=NtsDualRollbackCoordinatorResearch.Verdict.STALE&&fresh.getAsBoolean(),"actual private native rollback stale");
                }else {
                    need(token==null,"withheld decision must not authorize a pair");
                    if(frozenAvailable){
                        need(prepareObservedResearch!=null,"original native prepare bound missing");
                        final long viewSerial=serial;
                        BooleanSupplier fresh=()->active()&&serial==viewSerial&&h.clock.elapsed()<=deadline&&
                            mostRecent==b&&exactNativePrior==proof&&lastCurrentAck==a&&minuteAgrees&&
                            fence.owns(epoch,lease,ownerGeneration,ownerJob,profileRevision,h.source,h.transport,actualWorker)&&
                            h.source.rollingProofCurrent(h.fixed,session)&&h.transport.currentRollingAcknowledgement(a,session);
                        try{
                            if(!fresh.getAsBoolean())return;
                            String raw=new JSONObject().put("serial",viewSerial).put("session",session)
                                .put("revision",profileRevision).put("owner_generation",ownerGeneration).toString();
                            JSONObject v=audit.call(actualWorker,"take_frozen",raw,deadline).getJSONObject("result");
                            if(!fresh.getAsBoolean())return;
                            String text=NtsForegroundFrozenView.render(v,minute,prepareObservedResearch,finalObservedResearch);
                            if(text!=null)display.frozen(text,fresh);
                        }catch(Exception refused){throw new IllegalStateException("bounded frozen view refused");}
                    }
                }
                lease.completed(minute);auditedMinutes.add(minute);
                try{audit.record(new JSONObject().put("event","completed").put("minute",minute).put("sequence",b.next())
                    .put("elapsed",h.clock.elapsed()).put("decision",d.name()).put("ready",false).put("publish",false)
                    .put("nativeAck",true).put("raw_and_dual_minute_agree",true).put("ackWall",currentAckWall)
                    .put("restStampCount",restStampMap.size()).put("observedLow",finalObservedResearch[0]).put("observedHigh",finalObservedResearch[1])
                    .put("privateRollback",rollback).put("finalSerial",serial).put("rollbackEndedWall",h.clock.wall()).put("rollbackEndedElapsed",h.clock.elapsed())
                    .put("ackElapsed",currentAckElapsed).put("callbackConfirmedElapsed",lastCallbackElapsed).put("decisionDeadline",deadline));}
                catch(Exception refused){throw new IllegalStateException("normal completed audit refused");}
            }
        });
        c.run();
    }
}
