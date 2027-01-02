package expo.modules.btclocalanalysis;

import java.util.*;
import java.util.concurrent.*;
import org.json.*;
import android.os.SystemClock;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Disposable app-module experiment only; added to explicit research APK
 * by its workflow, not built into normal application sources. */
public final class NtsSourceTurnoverPortLab {
    public interface Bridge {
        // Returns exact native before/after and worker receipt; all raw
        // public evidence is captured independently by instrumentation.
        JSONObject call(String mode,String raw,long deadline)throws Exception;
        void trace(JSONObject record)throws Exception;
        void rateLimit(long now,long delay);
        boolean revokeWorkerOwner()throws Exception;
    }
    private final NtsInitialEvidenceCapture.Handoff h;
    private final String socketOwner=UUID.randomUUID().toString();
    private final Bridge bridge;
    private final long session,end,start;
    private String turnoverKind="";
    private final RollingPublicReader reader;
    private final ExecutorService rest=Executors.newSingleThreadExecutor();
    private final Set<Long> decisions=new TreeSet<>();
    private long serial,lastWall,lastElapsed,lastCalibrated,lastUpper;
    private int steps,candidates;
    private RollingFrameBuffer.Batch mostRecent;
    private NtsTimeLedger.Bounds batchBounds;
    private boolean minuteAgrees,finished,naturalStop,plannedRetired;private final boolean firstSegment;
    private long firstCurrentElapsed=-1L;
    private NtsStreamingProvider.PriorProofResearch exactNativePrior;
    private NtsWorkerMappingResearch.Mapping exactWorkerMapping;
    private RollingFrameBuffer.Receipt lastCurrentAck;private long currentAckWall,currentAckElapsed,lastCallbackElapsed;
    private NtsSourceTurnoverPortLab(NtsInitialEvidenceCapture.Handoff h,Bridge bridge,boolean firstSegment,long studyTarget)throws Exception{
        this.h=h;this.bridge=bridge;this.firstSegment=firstSegment;
        session=h.initial.session;start=h.clock.elapsed();
        // Separate source turnover availability study, NOT the old 120min
        // controlled wire test. First can really escape, otherwise retire at
        // 4 confirmed minutes; second is original short 4min research.
        need(studyTarget==0L,"separate bounded source turnover study");
        end=start+(firstSegment?300000L:300000L);
        lastWall=h.initial.wall;lastElapsed=h.initial.elapsed;
        reader=new RollingPublicReader(h.clock,h.initial.startWall,h.initial.startElapsed,h.initialReads,h.active,h.pacer,(w,e)->{
            NtsTimeLedger.Bounds b=h.source.rollingExternal(h.fixed,session,w,e);
            return b==null?null:new long[]{b.low,b.high};
        });
    }
    public static boolean run(Object handoff,Bridge bridge,boolean firstSegment,long studyTarget)throws Exception{
        if(!(handoff instanceof NtsInitialEvidenceCapture.Handoff)||bridge==null)return false;
        NtsSourceTurnoverPortLab x=new NtsSourceTurnoverPortLab((NtsInitialEvidenceCapture.Handoff)handoff,bridge,firstSegment,studyTarget);
        try{
            bridge.trace(new JSONObject().put("event","segment_open").put("socket",x.socketOwner)
                .put("session",x.session).put("startWall",x.h.initial.startWall).put("startElapsed",x.h.initial.startElapsed)
                .put("initialWall",x.h.initial.wall).put("initialElapsed",x.h.initial.elapsed)
                .put("handoffWall",x.h.clock.wall()).put("handoffElapsed",x.start)
                .put("ready",false).put("publish",false));
            try{return x.loop();}
            catch(Exception failure){
                if(firstSegment&&x.qualifyActualEscape(failure))return true;
                throw failure;
            }
        }finally{
            // Exactly like original foreground cleanup: no retry owner can
            // be released while an old public REST reader is still running.
            x.finished=true;x.h.transport.close();x.rest.shutdownNow();
            boolean interrupted=false;
            while(!x.rest.isTerminated()){
                try{x.rest.awaitTermination(1L,TimeUnit.SECONDS);}
                catch(InterruptedException e){interrupted=true;}
            }
            boolean workerOwnerRevoked=false;
            try{workerOwnerRevoked=bridge.revokeWorkerOwner();}
            finally{
                bridge.trace(new JSONObject().put("event","cleanup").put("readerJoined",x.rest.isTerminated())
                    .put("workerOwnerRevoked",workerOwnerRevoked).put("termination",x.h.transport.terminationSummary())
                    .put("networkEnded",x.h.transport.networkEnded()).put("timingFault",x.h.transport.timingFailure()!=null)
                    .put("volumeFault",x.h.transport.volumeRegression()).put("controlledCut",false).put("turnoverKind",x.turnoverKind)
                    .put("ready",false).put("publish",false));
                if(interrupted)Thread.currentThread().interrupt();
            }
            if(!workerOwnerRevoked)throw new IllegalStateException("old worker owner revoke unconfirmed; no retry");
        }
    }
    private boolean qualifyActualEscape(Exception failure)throws Exception{
        String reason=failure.getMessage();
        if(!("fixed batch cutoff".equals(reason)||"native source refused fixed rolling proof".equals(reason))||
                firstCurrentElapsed<0L||decisions.size()<2||h.transport.networkEnded()||h.transport.volumeRegression()||h.transport.timingFailure()!=null)return false;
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
        turnoverKind="ACTUAL_FIXED_ESCAPE";
        bridge.trace(new JSONObject().put("event","source_turnover").put("kind",turnoverKind).put("wall",h.clock.wall()).put("elapsed",h.clock.elapsed())
            .put("completed_minutes",new JSONArray(decisions)).put("sourceRevoked",true).put("sourceReason",h.source.reason())
            .put("fixedLow",a).put("fixedHigh",b).put("actualLow",l).put("actualHigh",u).put("ready",false).put("publish",false));
        return true;
    }
    private static void need(boolean b,String code){if(!b)throw new IllegalStateException(code);}
    private boolean active(){return !finished&&!naturalStop&&h.active.getAsBoolean()&&h.clock.elapsed()<end+10000L;}
    private static String sha(String value)throws Exception{
        StringBuilder s=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)))s.append(String.format(Locale.ROOT,"%02x",b&255));
        return s.toString();
    }
    private JSONObject request(String mode,String raw,long deadline)throws Exception{
        need(active()&&h.clock.elapsed()<deadline,"original research deadline or owner");
        JSONObject response=bridge.call(mode,raw,deadline);
        need(response!=null&&h.clock.elapsed()<=deadline&&active(),"native worker response deadline");
        JSONObject r=response.getJSONObject("result");
        need(Boolean.FALSE.equals(r.opt("ready"))&&Boolean.FALSE.equals(r.opt("publish"))&&!r.optBoolean("refused"),"worker refused "+r.optString("reason").substring(0,Math.min(160,r.optString("reason").length())));
        return response;
    }
    private void calibrate()throws Exception{
        JSONArray samples=new JSONArray();String context=null;
        List<NtsWorkerMappingResearch.Sample> nativeSamples=new ArrayList<>();
        for(int i=0;i<16;i++){
            JSONObject e=request("probe","",Math.min(end+8000L,h.clock.elapsed()+1000L)),r=e.getJSONObject("result");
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
        JSONObject r=request("calibrate",samples.toString(),Math.min(end+8000L,h.clock.elapsed()+1000L)).getJSONObject("result");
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
        if(proof==null){
            // Terminal native proof refusal, before any worker dispatch or
            // owner teardown. Record only existing bounded public source
            // and coordinates; do not retry or derive new market evidence.
            bridge.trace(new JSONObject().put("event","source_proof_refused").put("session",session)
                .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("next",b.next())
                .put("diagnostic",h.source.proofDiagnosticSnapshot()).put("ready",false).put("publish",false));
        }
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
        bridge.trace(new JSONObject().put("event","prior_slice_binding").put("serial",id).put("mode",mode)
            .put("firstIndex",bound[0]).put("acceptedCount",bound[1]).put("capturedWall",bound[2]).put("capturedElapsed",bound[3])
            .put("leftLow",bound[4]).put("leftHigh",bound[5]).put("rightLow",bound[6]).put("rightHigh",bound[7])
            .put("low",bound[8]).put("high",bound[9]).put("nativeMappingVerified",true).put("ready",false).put("publish",false));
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
    private boolean loop()throws Exception{
        calibrate();
        RollingForegroundController<JSONObject> c=new RollingForegroundController<>(new RollingForegroundController.Port<JSONObject>(){
            public boolean active(){return NtsSourceTurnoverPortLab.this.active();}
            public long wall(){return h.clock.wall();}
            public long elapsed(){return h.clock.elapsed();}
            public void sleep(long ms)throws InterruptedException{h.clock.sleep(ms);}
            public RollingFrameBuffer.Batch checkpoint(){
                try{if(h.clock.elapsed()-lastCalibrated>=25000L&&h.clock.elapsed()+5000L<end)calibrate();}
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
                mostRecent=b;
                batchBounds=h.source.rollingExternal(h.fixed,session,b.wall,b.elapsed);
                if(batchBounds==null){
                    // Preserve actual refused cutoff and native source reason
                    // before owner teardown overwrites it; no retry/retiming.
                    bridge.trace(new JSONObject().put("event","source_cutoff_refused").put("session",session)
                        .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("next",b.next())
                        .put("source",h.source.cutoffDiagnosticSnapshot()).put("ready",false).put("publish",false));
                }
                need(batchBounds!=null,"fixed batch cutoff");
                JSONObject r=evaluate("step",delta(b,update),deadline);
                need(r.getLong("next_frame")==b.next(),"exact native sequence");
                lastWall=b.wall;lastElapsed=b.elapsed;steps++;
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
                    catch(ClosedPairPolicy.Failure e){if(e.reason==ClosedPairPolicy.Reason.RATE_LIMIT)bridge.rateLimit(h.clock.elapsed(),e.cooldownMs);throw e;}
                });
            }
            public void display(String state){} // No UI strategy/payload.
            public void trace(RollingFrameBuffer.Batch b,RollingForegroundController.Step step,RollingFrameBuffer.Receipt ack,
                    boolean current,boolean pending,boolean prepared,String action,String state){
                try{bridge.trace(new JSONObject().put("event","step").put("session",session).put("first",b.first)
                    .put("next",b.next()).put("wall",b.wall).put("elapsed",b.elapsed).put("accepted",ack.accepted)
                    .put("caught_up",ack.caughtUp).put("current",current).put("pending",pending).put("prepared",prepared)
                    .put("action",action).put("state",state).put("ready",false).put("publish",false));}
                catch(Exception e){throw new IllegalStateException("step audit",e);}
                // Start the controlled outage only after a real completed
                // decision, current acknowledged trace and no pending REST.
                // Host actually disables the disposable emulator interfaces.
                if(firstCurrentElapsed<0L&&current){
                    firstCurrentElapsed=b.elapsed;
                    if(firstSegment)try{bridge.trace(new JSONObject().put("event","study_start").put("wall",b.wall).put("elapsed",b.elapsed).put("ready",false).put("publish",false));}
                    catch(Exception e){throw new IllegalStateException("actual long study start",e);}
                }
                if(firstSegment&&firstCurrentElapsed>=0L&&b.elapsed-firstCurrentElapsed>=240000L&&
                        decisions.size()>=2&&current&&!pending&&!prepared&&!plannedRetired){
                    try{
                        if(!h.active.getAsBoolean()||!h.source.rollingProofCurrent(h.fixed,session)||!h.transport.currentRollingAcknowledgement(ack,session))return; // wait for actual current or terminal refusal
                        h.source.close();
                        need(h.source.current()==null&&!h.active.getAsBoolean(),"old source must be revoked");
                        plannedRetired=true;naturalStop=true;turnoverKind="PLANNED_RETIREMENT";
                        bridge.trace(new JSONObject().put("event","source_turnover").put("kind",turnoverKind).put("wall",h.clock.wall()).put("elapsed",h.clock.elapsed())
                            .put("completed_minutes",new JSONArray(decisions)).put("sourceRevoked",true).put("sourceReason",h.source.reason()).put("ready",false).put("publish",false));
                    }catch(Exception e){throw new IllegalStateException("planned source retirement failed",e);}
                }
                if(!firstSegment&&firstCurrentElapsed>=0L&&b.elapsed-firstCurrentElapsed>=240000L&&current&&!pending&&!prepared){
                    try{bridge.trace(new JSONObject().put("event","study_end").put("wall",b.wall).put("elapsed",b.elapsed).put("ready",false).put("publish",false));}
                    catch(Exception e){throw new IllegalStateException("actual long study final current",e);}
                    naturalStop=true;
                }
            }
            public void completed(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long deadline){
                long minute=Math.floorDiv(b.wall,60000L);
                // Record the actual controller's current receipt after the
                // final original worker action. Never infer a second ack.
                need(lastCurrentAck==a&&minuteAgrees&&currentAckElapsed>=lastCallbackElapsed&&currentAckElapsed<=deadline,
                    "actual original final current receipt not proven");
                need(decisions.add(minute),"duplicate actual minute");
                if(d==RollingForegroundController.Decision.CANDIDATE)candidates++;
                try{bridge.trace(new JSONObject().put("event","completed").put("minute",minute).put("sequence",b.next())
                    .put("elapsed",h.clock.elapsed()).put("decision",d.name()).put("ready",false).put("publish",false)
                    .put("nativeAck",true).put("raw_and_dual_minute_agree",true).put("ackWall",currentAckWall)
                    .put("ackElapsed",currentAckElapsed).put("callbackConfirmedElapsed",lastCallbackElapsed).put("decisionDeadline",deadline));}
                catch(Exception e){throw new IllegalStateException("actual completion audit",e);}
            }
        });
        c.run();
        boolean duration=naturalStop&&!firstSegment&&firstCurrentElapsed>=0L&&h.clock.elapsed()-firstCurrentElapsed>=240000L&&h.active.getAsBoolean();
        bridge.trace(new JSONObject().put("event","end").put("duration_ms",h.clock.elapsed()-start).put("steps",steps)
            .put("completed_minutes",new JSONArray(decisions)).put("candidate_count",candidates).put("same_socket",true)
            .put("ready",false).put("publish",false).put("duration_met",duration)
            .put("controlled_cut",false).put("turnoverKind",turnoverKind));
        return (firstSegment?plannedRetired:duration)&&steps>20&&decisions.size()>=2;
    }
}
