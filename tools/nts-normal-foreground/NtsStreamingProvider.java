package expo.modules.btclocalanalysis;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.SystemClock;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;
import org.json.JSONArray;

/** Foreground-only native independent clock research provider. Not exported
 * to JS, cannot accept a caller-provided time or market data. Bounded nine
 * query session for FIRST capture only; no rolling strategies here. All
 * callbacks are private JNI, cryptographic verification occurs in Go before
 * conditional receipt arithmetic in Java. Network/lifecycle revocation is
 * immediate; a late native result is discarded, never used to trade. */
final class NtsStreamingProvider implements AutoCloseable {
    private static native int nativeStream(Receiver receiver);
    private static native int nativeStreamLong(Receiver receiver);
    private final ConnectivityManager cm;
    private final String applicationPackage;
    private int plannedSamples=9;
    private volatile ClosedAnalysisPane.NtsForegroundLease foreground;
    private NtsFixedSessionStudy.Batch lastRollingProofBatch;
    // Dedicated research-only native proof handle. Never serialized or exposed
    // to general WebView; source receipt data remains the original proof.
    private PriorProofResearch lastPriorProofResearch;
    static final class PriorProofResearch {
        private final NtsTimeLedger.AcceptedSliceResearch slice;
        private final NtsFixedSessionStudy fixed;
        private final NtsFixedSessionStudy.Batch batch;
        private final String raw;
        private PriorProofResearch(NtsTimeLedger.AcceptedSliceResearch slice,NtsFixedSessionStudy fixed,NtsFixedSessionStudy.Batch batch,String raw){
            this.slice=slice;this.fixed=fixed;this.batch=batch;this.raw=raw;
        }
    }
    private final NtsTimeLedger ledger=new NtsTimeLedger();
    private final AtomicBoolean active=new AtomicBoolean(false);
    private final ArrayList<String> rows=new ArrayList<>(),corroboration=new ArrayList<>();
    private String network,generation;
    private ConnectivityManager.NetworkCallback callback;
    private Thread worker;
    private boolean started,tls,finished;
    private int index;
    private long attemptM,attemptW,attemptB;
    private boolean pendingAttempt;
    private String failure="not started";
    private String deniedCoordinate="";
    private JSONObject terminalProofEvidence;
    NtsStreamingProvider(Context context){applicationPackage=context.getPackageName();cm=(ConnectivityManager)context.getApplicationContext().getSystemService(Context.CONNECTIVITY_SERVICE);}
    private static NtsTimeLedger.Point now(){return new NtsTimeLedger.Point(System.currentTimeMillis(),SystemClock.elapsedRealtime());}
    private String activeNetwork(){
        if(cm==null)return "";
        Network n=cm.getActiveNetwork();if(n==null)return "";
        NetworkCapabilities c=cm.getNetworkCapabilities(n);LinkProperties l=cm.getLinkProperties(n);
        if(c==null||l==null||l.getInterfaceName()==null||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED))return "";
        return n.toString()+":"+l.getInterfaceName();
    }
    synchronized String reason(){return failure;}
    synchronized boolean finished(){return finished;}
    synchronized String denialEvidence(){return deniedCoordinate;}
    private synchronized boolean fail(String reason){failure=reason;active.set(false);lastRollingProofBatch=null;lastPriorProofResearch=null;ledger.revoke(reason);return false;}
    private boolean stillActive(){if(!active.get())return false;
        if(foreground!=null&&!foreground.active())return fail("foreground owner revoked");try{if(!network.equals(activeNetwork()))return fail("network revoked");return true;}catch(RuntimeException e){return fail("network unavailable");}}
    synchronized boolean start(){return startBounded(9);}
    /** Isolated lab only; no normal-app/strategy activation. Separate JNI
     * entry point prevents a caller changing the initial capture's scope. */
    synchronized boolean startLongStudy(){
        if(!"org.btcaipro.ntsstreamlab".equals(applicationPackage)&&
            !"com.btcaipro.app.ntsrollinglab".equals(applicationPackage))return false;
        return startBounded(365);
    }
    synchronized boolean startForeground(ClosedAnalysisPane.NtsForegroundLease lease){
        if(started||lease==null||!lease.active()||lease.source!=this||!"com.btcaipro.app.previewhistory".equals(applicationPackage))return false;
        foreground=lease;
        return startBounded(365);
    }
    boolean closeAndJoin(){
        close();Thread thread;
        synchronized(this){thread=worker;}
        if(thread==null)return true;
        boolean interrupted=false;long until=SystemClock.elapsedRealtime()+30000L;
        try{
            while(thread.isAlive()&&SystemClock.elapsedRealtime()<until){
                try{thread.join(Math.max(1L,Math.min(1000L,until-SystemClock.elapsedRealtime())));}
                catch(InterruptedException e){interrupted=true;}
            }
            return !thread.isAlive()&&current()==null;
        }finally{if(interrupted)Thread.currentThread().interrupt();}
    }
    private boolean startBounded(int count){
        if(started||Build.VERSION.SDK_INT<33||cm==null)return false;
        started=true;plannedSamples=count;if(foreground!=null&&!foreground.active())return fail("foreground owner revoked");network=activeNetwork();if(network.isEmpty())return fail("no validated default network");
        try{System.loadLibrary("ntsclockauthority");}catch(LinkageError e){return fail("independent NTS native library unavailable");}
        active.set(true);failure="warming NTS";
        callback=new ConnectivityManager.NetworkCallback(){
            @Override public void onAvailable(Network n){if(active.get()&&!network.startsWith(n.toString()+":"))fail("network generation changed");}
            @Override public void onLost(Network n){if(active.get())fail("network lost");}
            @Override public void onCapabilitiesChanged(Network n,NetworkCapabilities c){if(active.get()&&(!network.startsWith(n.toString()+":")||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)))fail("network capability revoked");}
            @Override public void onLinkPropertiesChanged(Network n,LinkProperties p){if(active.get()&&!network.equals(n.toString()+":"+p.getInterfaceName()))fail("network interface changed");}
        };
        try{cm.registerDefaultNetworkCallback(callback);}catch(RuntimeException e){return fail("network listener unavailable");}
        worker=new Thread(()->{
            try{int status=plannedSamples==365?nativeStreamLong(new Receiver()):nativeStream(new Receiver());synchronized(this){finished=true;if(active.get()&&(status!=0||index!=plannedSamples||pendingAttempt))fail("NTS capture reference ended or refused");}}
            catch(Throwable e){synchronized(this){finished=true;if(active.get())fail("NTS native acquisition failed: "+e.getClass().getSimpleName());}}
        },"btc-nts-research");worker.start();return true;
    }
    /** Synchronous callback held only while nativeStream runs; never exported
     * to WebView or accepted as external data. Keep public methods for JNI. */
    final class Receiver {
        public boolean isActive(){return stillActive();}
        public boolean onRow(String text){return consume(text);}
    }
    private static boolean flag(JSONObject j,String key,boolean value){return Boolean.valueOf(value).equals(j.opt(key));}
    private static long n(JSONObject row,String k)throws Exception{Object x=row.get(k);if(!(x instanceof Long)&&!(x instanceof Integer))throw new IllegalStateException("noninteger receipt field");return ((Number)x).longValue();}
    private static String str(JSONObject j,String k)throws Exception{Object x=j.get(k);if(!(x instanceof String))throw new IllegalStateException("nonstring receipt field");return (String)x;}
    private static boolean hex(String x,int len){if(x==null||x.length()!=len)return false;for(int i=0;i<len;i++){char c=x.charAt(i);if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;}return true;}
    private synchronized boolean consume(String text){
        if(!stillActive())return false;
        try{
            if(text==null||text.length()>8192||rows.size()>=3+2*plannedSamples)return fail("receipt bounds");
            JSONObject j=new JSONObject(text);String kind=j.optString("kind","");rows.add(text.trim());
            if("start".equals(kind)){
                if(rows.size()!=1||generation!=null||n(j,"count")!=plannedSamples||!"android".equals(str(j,"os"))||!"time.cloudflare.com".equals(str(j,"host"))||!flag(j,"ready",false)||!flag(j,"publish",false))return fail("NTS start scope");
                generation=str(j,"generation");if(!hex(generation,32))return fail("generation identity");ledger.begin(generation,network);return true;
            }
            if("tls".equals(kind)){
                if(rows.size()!=2||generation==null||tls||!flag(j,"verified",true)||!"ntske/1".equals(str(j,"alpn"))||!"time.cloudflare.com:4460".equals(str(j,"server"))||!"162.159.200.1:4460".equals(str(j,"dial_target"))||!hex(str(j,"cert_sha256"),64))return fail("native TLS provenance");
                tls=true;return true;
            }
            if(!tls||!generation.equals(str(j,"generation"))||n(j,"index")!=index)return fail("native attempt lineage");
            if("attempt".equals(kind)){
                if(pendingAttempt||rows.size()!=3+2*index||index>=plannedSamples)return fail("duplicate/out-of-order attempt");
                attemptM=n(j,"m0_ns");attemptW=n(j,"w0_ns");attemptB=n(j,"boot0_ns");pendingAttempt=true;return true;
            }
            if(!"authenticated_sample".equals(kind)||!pendingAttempt||rows.size()!=4+2*index||n(j,"m0_ns")!=attemptM||n(j,"w0_ns")!=attemptW||n(j,"boot0_ns")!=attemptB||!flag(j,"authenticated",true)||!flag(j,"conditional_valid",true)||!flag(j,"ready",false)||!flag(j,"publish",false)||!flag(j,"utc_authority_established",false))return fail("native sample refused or malformed");
            long a=SystemClock.elapsedRealtime(),w=System.currentTimeMillis();
            long os;
            try{os=SystemClock.currentNetworkTimeClock().millis();}
            catch(RuntimeException e){deniedCoordinate=new JSONObject().put("phase","os_read").put("elapsed",a).put("wall",w).put("exception",e.getClass().getSimpleName()).toString();return fail("OS network clock unavailable");}
            long osEnd=SystemClock.elapsedRealtime(),osEndWall=System.currentTimeMillis();
            deniedCoordinate=new JSONObject().put("phase","os_bracket").put("elapsed",a).put("wall",w).put("os",os).put("endElapsed",osEnd).put("endWall",osEndWall).toString();
            if(osEnd<a||osEnd-a>NtsTimeLedger.OS_READ_BRACKET||osEndWall<w||Math.abs((osEndWall-w)-(osEnd-a))>5L)
                return fail("OS corroboration clock read bracket or raw continuity");
            int stratum=Math.toIntExact(n(j,"stratum")),leap=Math.toIntExact(n(j,"leap"));
            NtsReceiptMath.WireReceipt raw=new NtsReceiptMath.WireReceipt(generation,str(j,"uid_sha256"),network,str(j,"source"),str(j,"ntp_destination"),str(j,"public_header_hex"),true,true,false,false,4,stratum,leap,
                n(j,"m0_ns"),n(j,"m1_ns"),n(j,"boot0_ns"),n(j,"boot1_ns"),n(j,"w0_ns"),n(j,"w1_ns"),n(j,"t1_ns"),n(j,"t2_ns"),n(j,"t3_ns"),n(j,"t4_ns"),n(j,"reference_ns"),n(j,"root_delay_ns"),n(j,"root_dispersion_ns"),n(j,"precision_ns"),n(j,"round_trip_ns"));
            NtsTimeLedger.Sample sample=NtsReceiptMath.derive(raw,os,a,w,osEnd,osEndWall);NtsTimeLedger.Point observed=now();
            if(sample==null)return fail("native independent receipt arithmetic rejected");
            deniedCoordinate=new JSONObject(deniedCoordinate).put("phase","ledger_accept").put("observedElapsed",observed.elapsed).put("observedWall",observed.wall).put("low",sample.bounds.low).put("high",sample.bounds.high).toString();
            if(!ledger.accept(sample,observed,activeNetwork()))return fail("native reference rejected: "+ledger.reason());
            corroboration.add(new JSONObject().put("generation",generation).put("uid",raw.uid).put("osTime",os).put("osElapsed",a).put("osWall",w).put("osEndElapsed",osEnd).put("osEndWall",osEndWall).put("observedWall",observed.wall).put("observedElapsed",observed.elapsed).put("network",network).toString());
            pendingAttempt=false;index++;failure=ledger.reason();deniedCoordinate="";return true;
        }catch(Exception e){return fail("native receipt or OS corroboration refused: "+e.getClass().getSimpleName());}
    }
    synchronized NtsTimeLedger.Bounds current(){if(!stillActive())return null;return ledger.current(now(),network);}
    synchronized NtsTimeLedger.Bounds external(long wall,long elapsed){
        if(!stillActive())return null;
        return ledger.external(new NtsTimeLedger.Point(wall,elapsed),now(),network);
    }
    synchronized NtsTimeLedger.Hull capture(List<NtsTimeLedger.Point> points){if(!stillActive())return null;return ledger.capture(points,now(),network);}
    /** Snapshot completed cryptographically validated receipt pairs and the
     * exact external raw-point hull under one provider monitor. A pending
     * attempt remains in the raw audit; it cannot certify any point. This
     * private object is only for the nonpublishing native capture handoff. */
    synchronized String captureProof(List<NtsTimeLedger.Point> points,long marketSession){
        if(plannedSamples!=9||marketSession<=0L||!stillActive()||index<3||index>9||generation==null||
            corroboration.size()!=index||rows.size()!=2+2*index+(pendingAttempt?1:0))return null;
        NtsTimeLedger.Point observed=now();
        NtsTimeLedger.Hull hull=ledger.capture(points,observed,network);
        if(hull==null){fail("external point proof refused");return null;}
        try{
            JSONArray completed=new JSONArray(),os=new JSONArray();
            for(int i=0;i<2+2*index;i++)completed.put(new JSONObject(rows.get(i)));
            for(String line:corroboration)os.put(new JSONObject(line));
            JSONObject result=new JSONObject().put("kind","native-nts-capture-research-v2")
                .put("marketSession",marketSession).put("generation",generation).put("network",network)
                .put("capturedWall",observed.wall).put("capturedElapsed",observed.elapsed)
                .put("samples",index).put("attemptPending",pendingAttempt)
                .put("rows",completed).put("os",os)
                .put("hull",new JSONObject().put("origin",hull.origin.elapsed).put("low",hull.bounds.low).put("high",hull.bounds.high))
                .put("ready",false).put("publish",false);
            // Bound all serialized evidence; JavaScript never supplies it.
            String encoded=result.toString();if(encoded.length()>65536){fail("reference proof exceeds evidence cap");return null;}
            return encoded;
        }catch(Exception e){fail("reference evidence serialization");return null;}
    }
    /** Nonpublishing lab: choose a fixed source-origin interval before
     * reading any market content. Native caller supplies actual socket open
     * coordinate, predetermined margin, and exact owner session. */
    synchronized NtsFixedSessionStudy openFixedStudy(long marketSession,long rawWall,long rawElapsed,long margin){
        if(plannedSamples!=365||!stillActive()||generation==null)return null;
        return NtsFixedSessionStudy.open(ledger,network,generation,marketSession,
            new NtsTimeLedger.Point(rawWall,rawElapsed),now(),margin);
    }
    /** Atomic bounded proof slice: still-valid actual samples from the same
     * native generation. Include a preceding receipt before earliest-90s
     * to reproduce earlier 3-sample certification. Full audit kept private.
     * Never authoritative JS-supplied fields or cross-generation reuse. */
    // Diagnostics are captured only on a terminal refusal, under the same
    // provider monitor, before fail() overwrites ledger reason. No fresh
    // time query, proof retry, new sample, or market authority is created.
    private void recordProofDenial(String stage,NtsFixedSessionStudy fixed,List<NtsTimeLedger.Point> points,
            long session,NtsTimeLedger.Point observed,int first,long threshold){
        try{
            JSONArray coordinates=new JSONArray();int count=points==null?-1:points.size();
            if(points!=null&&count<=8192)for(NtsTimeLedger.Point p:points)
                coordinates.put(p==null?JSONObject.NULL:new JSONObject().put("wall",p.wall).put("elapsed",p.elapsed));
            JSONObject e=new JSONObject().put("phase","rolling_proof").put("stage",stage).put("session",session)
                .put("sourceReasonBeforeFail",failure).put("ledgerReason",ledger.reason()).put("fixedReason",fixed==null?"missing":fixed.cutoffDiagnostic())
                .put("acceptedCount",index).put("firstIndex",first).put("thresholdElapsed",threshold)
                .put("rawRowCount",rows.size()).put("osCount",corroboration.size()).put("attemptPending",pendingAttempt)
                .put("active",active.get()).put("finished",finished).put("pointCount",count)
                .put("pointsComplete",points!=null&&count<=8192).put("points",coordinates)
                .put("observedWall",observed.wall).put("observedElapsed",observed.elapsed);
            if(deniedCoordinate!=null&&!deniedCoordinate.isEmpty()&&deniedCoordinate.length()<=4096)e.put("previousDenial",deniedCoordinate);
            deniedCoordinate=e.toString();
            // Freeze the first actual refusal before another JNI callback can
            // change transient sample state, including a precondition failure.
            if(terminalProofEvidence==null)terminalProofEvidence=cutoffDiagnosticSnapshot();
        }catch(Exception ignored){deniedCoordinate="rolling_proof diagnostic serialization refused";}
    }
    synchronized JSONObject proofDiagnosticSnapshot()throws Exception{
        return terminalProofEvidence==null?cutoffDiagnosticSnapshot():new JSONObject(terminalProofEvidence.toString());
    }
    synchronized String rollingProof(NtsFixedSessionStudy fixed,List<NtsTimeLedger.Point> points,long session){
        lastRollingProofBatch=null;lastPriorProofResearch=null;
        if(plannedSamples!=365||fixed==null||session<=0L||!stillActive()||index<3||generation==null||
            corroboration.size()!=index||rows.size()!=2+2*index+(pendingAttempt?1:0)){
            recordProofDenial("precondition",fixed,points,session,now(),-1,-1L);return null;
        }
        NtsTimeLedger.Point observed=now();
        NtsFixedSessionStudy.Batch batch=fixed.verify(session,network,points,observed);
        if(batch==null){recordProofDenial("fixed_verify",fixed,points,session,observed,-1,-1L);fail("fixed reference escaped or raw point refused");return null;}
        int first=-1;long threshold=-1L;
        try{
            long oldest=points.get(0).elapsed;threshold=Math.max(0L,oldest-90000L);
            first=0;
            // The index order was validated at receipt generation; use
            // complete pairs only, not a pending query or future reference.
            for(int i=1;i<index;i++){
                JSONObject sample=new JSONObject(rows.get(3+2*i));
                if(n(sample,"boot1_ns")/1000000L<=threshold)first=i;
                else break;
            }
            if(index-first<3||index-first>12){recordProofDenial("slice_cap",fixed,points,session,observed,first,threshold);fail("rolling receipt slice cap");return null;}
            JSONArray complete=new JSONArray(),os=new JSONArray();
            complete.put(new JSONObject(rows.get(0)));complete.put(new JSONObject(rows.get(1)));
            for(int i=first;i<index;i++){
                complete.put(new JSONObject(rows.get(2+2*i)));complete.put(new JSONObject(rows.get(3+2*i)));
                os.put(new JSONObject(corroboration.get(i)));
            }
            JSONObject proof=new JSONObject().put("kind","native-nts-fixed-rolling-research-v1")
                .put("marketSession",session).put("generation",generation).put("network",network)
                .put("capturedWall",observed.wall).put("capturedElapsed",observed.elapsed)
                .put("firstIndex",first).put("acceptedCount",index).put("attemptPending",pendingAttempt)
                .put("rows",complete).put("os",os)
                .put("fixed",new JSONObject().put("originWall",batch.origin.wall).put("originElapsed",batch.origin.elapsed)
                    .put("low",batch.fixed.low).put("high",batch.fixed.high))
                .put("ready",false).put("publish",false);
            String raw=proof.toString();if(raw.length()>65536){recordProofDenial("size_cap_"+raw.length(),fixed,points,session,observed,first,threshold);fail("rolling proof size");return null;}
            NtsTimeLedger.AcceptedSliceResearch slice=ledger.sealAcceptedSliceResearch(generation,network,first,index,observed);
            if(slice==null){recordProofDenial("native_slice",fixed,points,session,observed,first,threshold);fail("native exact accepted source slice refused");return null;}
            lastRollingProofBatch=batch;lastPriorProofResearch=new PriorProofResearch(slice,fixed,batch,raw);return raw;
        }catch(Exception e){recordProofDenial("serialization_"+e.getClass().getSimpleName(),fixed,points,session,observed,first,threshold);fail("rolling proof refused");return null;}
    }
    synchronized PriorProofResearch bindActualPriorResearch(NtsFixedSessionStudy fixed,long session,String raw){
        PriorProofResearch p=lastPriorProofResearch;
        // This exact original receipt string was produced by this very
        // source object; no reconstructed JS JSON or foreign proof accepted.
        if(!stillActive()||p==null||p.fixed!=fixed||p.batch!=lastRollingProofBatch||
            p.batch.session!=session||p.raw!=raw)return null;
        return p;
    }
    /** Exact point only from this actual sealed native batch. Never derive it
     * from a later receipt, arbitrary raw coordinate or WebView reply. */
    synchronized long[] actualRestStampResearch(PriorProofResearch p,NtsFixedSessionStudy fixed,long session,long wall,long elapsed){
        if(!stillActive()||p==null||p!=lastPriorProofResearch||p.batch!=lastRollingProofBatch||
            p.fixed!=fixed||p.batch.session!=session)return null;
        NtsTimeLedger.Point q=new NtsTimeLedger.Point(wall,elapsed);
        NtsTimeLedger.Bounds f=p.batch.at(q),a=p.slice.point(q);
        if(!enclosed(a,f))return null;
        return new long[]{wall,elapsed,a.low,a.high,p.slice.first,p.slice.count,p.slice.captured.wall,p.slice.captured.elapsed};
    }
    private static boolean enclosed(NtsTimeLedger.Bounds a,NtsTimeLedger.Bounds b){
        return a!=null&&b!=null&&a.valid()&&b.valid()&&b.low<=a.low&&a.high<=b.high;
    }
    /** Reject-only actual research arithmetic. Existing native causal ACK,
     * source current, raw worker receipt, and all original strategy gates
     * remain required. Worker hypotheses never become a current authority. */
    synchronized long[] priorActualCallbackResearch(PriorProofResearch p,long session,long cutoffWall,long cutoffElapsed,
            long beforeUs,long afterUs,long wallBefore,long wallAfter,long wall,long priorLo,long priorHi){
        if(p==null||lastPriorProofResearch!=p||lastRollingProofBatch!=p.batch||p.batch.session!=session||
            !rollingProofCurrent(p.fixed,session)||p.batch.at(new NtsTimeLedger.Point(cutoffWall,cutoffElapsed))==null||
            beforeUs<0L||afterUs<beforeUs||afterUs-beforeUs>2000000L||wallBefore>wall||wall>wallAfter||
            priorLo<beforeUs||priorHi<priorLo||priorHi-beforeUs>2000000L||priorLo>afterUs||
            beforeUs/1000L<p.slice.captured.elapsed||wallBefore<p.slice.captured.wall)return null;
        long lo=priorLo/1000L,hi=(priorHi+999L)/1000L;
        if(hi-lo>20L||lo<cutoffElapsed||hi-cutoffElapsed>2000L||wall<cutoffWall||wall-cutoffWall>2000L||
            Math.abs((wall-cutoffWall)-(lo-cutoffElapsed))>10L||Math.abs((wall-cutoffWall)-(hi-cutoffElapsed))>10L)return null;
        NtsTimeLedger.Point a=new NtsTimeLedger.Point(wall,lo),b=new NtsTimeLedger.Point(wall,hi);
        NtsTimeLedger.Bounds left=p.slice.point(a),right=p.slice.point(b);NtsTimeLedger.Bounds[] same=p.slice.sameEarliest(a,b);
        long d0=lo-p.batch.origin.elapsed,d1=hi-p.batch.origin.elapsed;
        NtsTimeLedger.Bounds f0=new NtsTimeLedger.Bounds(p.batch.fixed.low+d0,p.batch.fixed.high+d0),f1=new NtsTimeLedger.Bounds(p.batch.fixed.low+d1,p.batch.fixed.high+d1);
        if(same==null||!enclosed(left,f0)||!enclosed(right,f1)||!enclosed(same[0],f0)||!enclosed(same[1],f1))return null;
        long d=hi-lo,l=Math.min(Math.min(same[0].low,same[1].low-d),left.low),u=Math.max(Math.max(same[0].high+d,same[1].high),right.high);
        if(f0.low>l||l>left.low||right.high>u||u>f1.high||!rollingProofCurrent(p.fixed,session))return null;
        return new long[]{p.slice.first,p.slice.count,p.slice.captured.wall,p.slice.captured.elapsed,left.low,left.high,right.low,right.high,l,u};
    }
    /** Check only subsequent rolling reference receipts before original
     * native two-second worker acknowledgement. Not initial 15s handoff or
     * strategy authority; actual worker serial and socket remain required. */
    synchronized NtsTimeLedger.Bounds rollingExternal(NtsFixedSessionStudy fixed,long marketSession,long wall,long elapsed){
        if(plannedSamples!=365||!stillActive()||fixed==null)return null;
        NtsTimeLedger.Point observed=now();
        NtsTimeLedger.Bounds bounds=fixed.external(marketSession,network,new NtsTimeLedger.Point(wall,elapsed),observed);
        if(bounds==null){
            // Record only the actual refused coordinates while still holding
            // the original monitor, before fail() revokes the ledger.
            try{deniedCoordinate=new JSONObject().put("phase","rolling_external").put("pointWall",wall).put("pointElapsed",elapsed)
                .put("observedWall",observed.wall).put("observedElapsed",observed.elapsed)
                .put("fixedReason",fixed.cutoffDiagnostic()).put("ledgerReason",ledger.reason()).toString();}
            catch(Exception ignored){deniedCoordinate="rolling_external diagnostic serialization refused";}
            fail("rolling exact external reference refused");
        }
        return bounds;
    }
    synchronized boolean rollingProofCurrent(NtsFixedSessionStudy fixed,long marketSession){
        if(!stillActive()||fixed==null||lastRollingProofBatch==null||lastRollingProofBatch.session!=marketSession)return false;
        if(!fixed.currentBatch(lastRollingProofBatch,now(),network))return fail("rolling reference handoff revoked");
        return true;
    }
    /** Sanitized actual public authentication evidence for a terminal
     * cutoff refusal only. Does not call current(), mutate source, renew or
     * authorize market. Never includes key material, cookies or user data. */
    synchronized JSONObject cutoffDiagnosticSnapshot()throws Exception{
        JSONArray recent=new JSONArray(),os=new JSONArray();
        for(int i=Math.max(0,rows.size()-33);i<rows.size();i++){
            JSONObject raw=new JSONObject(rows.get(i)),safe=new JSONObject();
            for(String name:new String[]{"kind","generation","index","m0_ns","m1_ns","w0_ns","w1_ns","boot0_ns","boot1_ns",
                "authenticated","conditional_valid","source","ntp_destination","public_header_hex","uid_sha256","stratum","leap",
                "poll_ns","precision_ns","reference_ns","root_delay_ns","root_dispersion_ns","round_trip_ns",
                "t1_ns","t2_ns","t3_ns","t4_ns","ready","publish","utc_authority_established"}){
                Object value=raw.opt(name);if(value instanceof Integer||value instanceof Long||value instanceof Boolean||
                    value instanceof String&&((String)value).length()<=128)safe.put(name,value);
            }
            recent.put(safe);
        }
        for(int i=Math.max(0,corroboration.size()-16);i<corroboration.size();i++)os.put(new JSONObject(corroboration.get(i)));
        return new JSONObject().put("sourceReason",failure).put("denialEvidence",deniedCoordinate)
            .put("active",active.get()).put("finished",finished).put("acceptedCount",index).put("attemptPending",pendingAttempt)
            .put("publicRecentRows",recent).put("recentOs",os);
    }
    synchronized List<String> rawEvidence(){return new ArrayList<>(rows);}
    synchronized List<String> corroborationEvidence(){return new ArrayList<>(corroboration);}
    @Override public void close(){
        synchronized(this){fail("owner stop");}
        if(callback!=null&&cm!=null)try{cm.unregisterNetworkCallback(callback);}catch(RuntimeException ignored){}finally{callback=null;}
    }
}
