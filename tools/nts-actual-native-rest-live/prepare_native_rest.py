"""Exact prior-only native REST evidence overlay, disposable APK only."""
import hashlib,pathlib,sys
n=pathlib.Path(sys.argv[1])
def load(name,digest):
 p=n/name; b=p.read_bytes(); assert hashlib.sha256(b).hexdigest()==digest,name;return p,b.decode()
def one(s,a,b):
 assert s.count(a)==1,a;return s.replace(a,b)
p,s=load('NtsStreamingProvider.java','df32083cd89c49fd2110a697a36d0b55fd569260f7e3651e9f8bcb3c0981a5ba')
needle='    private static boolean enclosed(NtsTimeLedger.Bounds a,NtsTimeLedger.Bounds b){'
s=one(s,needle,'''    /** Exact point only from this actual sealed native batch. Never derive it
     * from a later receipt, arbitrary raw coordinate or WebView reply. */
    synchronized long[] actualRestStampResearch(PriorProofResearch p,NtsFixedSessionStudy fixed,long session,long wall,long elapsed){
        if(!stillActive()||p==null||p!=lastPriorProofResearch||p.batch!=lastRollingProofBatch||
            p.fixed!=fixed||p.batch.session!=session)return null;
        NtsTimeLedger.Point q=new NtsTimeLedger.Point(wall,elapsed);
        NtsTimeLedger.Bounds f=p.batch.at(q),a=p.slice.point(q);
        if(!enclosed(a,f))return null;
        return new long[]{wall,elapsed,a.low,a.high,p.slice.first,p.slice.count,p.slice.captured.wall,p.slice.captured.elapsed};
    }
'''+needle)
p.write_text(s)
p,s=load('NtsInitialEvidenceCapture.java','debb6f7e0f0b23e039615aa2c73384741ec05e53ea00ef4f4329c79924f9e14b')
s=one(s,'    static final class Handoff {','    private NtsStreamingProvider.PriorProofResearch exactFullPriorResearch;\n    static final class Handoff {')
s=one(s,'        final List<RestClockLedger.Entry> initialReads;','        final List<RestClockLedger.Entry> initialReads;\n        final NtsStreamingProvider.PriorProofResearch initialPriorResearch;')
s=one(s,'                ClosedPairPolicy.Clock clock,BooleanSupplier active){','                ClosedPairPolicy.Clock clock,BooleanSupplier active,NtsStreamingProvider.PriorProofResearch prior){')
s=one(s,'            this.pacer=pacer;this.fixed=fixed;this.source=source;this.clock=clock;this.active=active;','            this.pacer=pacer;this.fixed=fixed;this.source=source;this.clock=clock;this.active=active;this.initialPriorResearch=prior;')
s=one(s,'        if(proof==null)return null;\n        String raw=', '''        if(proof==null)return null;
        if(full&&fixed!=null){
            exactFullPriorResearch=provider.bindActualPriorResearch(fixed,session,proof);
            if(exactFullPriorResearch==null)return null;
        }
        String raw=''')
s=one(s,'new Handoff(socket,s,initialReads,pace,fixed,provider,clock,rollingActive)','new Handoff(socket,s,initialReads,pace,fixed,provider,clock,rollingActive,exactFullPriorResearch)')
p.write_text(s)
p,s=load('NtsSourceTurnoverPortLab.java','f29696cd196fa1f4d073136f2117bd102c1ac68a310426b996125b1b1369ab2f')
s=one(s,'    private NtsWorkerMappingResearch.Mapping exactWorkerMapping;', '''    private NtsWorkerMappingResearch.Mapping exactWorkerMapping;
    private final Map<NtsTimeLedger.Point,NtsPrivatePairAdapterResearch.Stamp> restStampMap=new HashMap<>();
    private long[] finalObservedResearch;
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
    }''')
s=one(s,'.put("handoffWall",x.h.clock.wall()).put("handoffElapsed",x.start)', '.put("handoffWall",x.h.clock.wall()).put("handoffElapsed",x.start)\n                .put("restStamps",x.initialStamps()).put("restStampCount",x.restStampMap.size())')
s=one(s,'        bridge.trace(new JSONObject().put("event","prior_slice_binding")','''        JSONArray stamps="step".equals(mode)?rollingStamps(data):new JSONArray();
        if("finalize".equals(mode))finalObservedResearch=new long[]{bound[8],bound[9]};
        bridge.trace(new JSONObject().put("event","prior_slice_binding")''')
s=one(s,'.put("low",bound[8]).put("high",bound[9]).put("nativeMappingVerified",true)', '.put("low",bound[8]).put("high",bound[9]).put("nativeMappingVerified",true)\n            .put("restStamps",stamps).put("restStampCount",restStampMap.size())')
s=one(s,'                need(decisions.add(minute),"duplicate actual minute");','''                need(finalObservedResearch!=null&&finalObservedResearch.length==2&&restStampMap.size()>=38,
                    "actual native final observed REST map missing");
                need(decisions.add(minute),"duplicate actual minute");''')
s=one(s,'.put("nativeAck",true).put("raw_and_dual_minute_agree",true).put("ackWall",currentAckWall)', '.put("nativeAck",true).put("raw_and_dual_minute_agree",true).put("ackWall",currentAckWall)\n                    .put("restStampCount",restStampMap.size()).put("observedLow",finalObservedResearch[0]).put("observedHigh",finalObservedResearch[1])')
s=one(s,'            x.finished=true;x.h.transport.close();x.rest.shutdownNow();','            x.finished=true;x.restStampMap.clear();x.finalObservedResearch=null;x.h.transport.close();x.rest.shutdownNow();')
s=one(s,'.put("workerOwnerRevoked",workerOwnerRevoked).put("termination",x.h.transport.terminationSummary())','.put("workerOwnerRevoked",workerOwnerRevoked).put("restMapCleared",x.restStampMap.isEmpty()).put("termination",x.h.transport.terminationSummary())')
p.write_text(s)
