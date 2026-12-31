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
    private final ConnectivityManager cm;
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
    NtsStreamingProvider(Context context){cm=(ConnectivityManager)context.getApplicationContext().getSystemService(Context.CONNECTIVITY_SERVICE);}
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
    private synchronized boolean fail(String reason){failure=reason;active.set(false);ledger.revoke(reason);return false;}
    private boolean stillActive(){if(!active.get())return false;try{if(!network.equals(activeNetwork()))return fail("network revoked");return true;}catch(RuntimeException e){return fail("network unavailable");}}
    synchronized boolean start(){
        if(started||Build.VERSION.SDK_INT<33||cm==null)return false;
        started=true;network=activeNetwork();if(network.isEmpty())return fail("no validated default network");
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
            try{int status=nativeStream(new Receiver());synchronized(this){finished=true;if(active.get()&&(status!=0||index!=9||pendingAttempt))fail("NTS capture reference ended or refused");}}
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
            if(text==null||text.length()>8192||rows.size()>=21)return fail("receipt bounds");
            JSONObject j=new JSONObject(text);String kind=j.optString("kind","");rows.add(text.trim());
            if("start".equals(kind)){
                if(rows.size()!=1||generation!=null||n(j,"count")!=9||!"android".equals(str(j,"os"))||!"time.cloudflare.com".equals(str(j,"host"))||!flag(j,"ready",false)||!flag(j,"publish",false))return fail("NTS start scope");
                generation=str(j,"generation");if(!hex(generation,32))return fail("generation identity");ledger.begin(generation,network);return true;
            }
            if("tls".equals(kind)){
                if(rows.size()!=2||generation==null||tls||!flag(j,"verified",true)||!"ntske/1".equals(str(j,"alpn"))||!"time.cloudflare.com:4460".equals(str(j,"server"))||!"162.159.200.1:4460".equals(str(j,"dial_target"))||!hex(str(j,"cert_sha256"),64))return fail("native TLS provenance");
                tls=true;return true;
            }
            if(!tls||!generation.equals(str(j,"generation"))||n(j,"index")!=index)return fail("native attempt lineage");
            if("attempt".equals(kind)){
                if(pendingAttempt||rows.size()!=3+2*index||index>=9)return fail("duplicate/out-of-order attempt");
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
        if(marketSession<=0L||!stillActive()||index<3||index>9||generation==null||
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
    synchronized List<String> rawEvidence(){return new ArrayList<>(rows);}
    synchronized List<String> corroborationEvidence(){return new ArrayList<>(corroboration);}
    @Override public void close(){
        synchronized(this){fail("owner stop");}
        if(callback!=null&&cm!=null)try{cm.unregisterNetworkCallback(callback);}catch(RuntimeException ignored){}finally{callback=null;}
    }
}
