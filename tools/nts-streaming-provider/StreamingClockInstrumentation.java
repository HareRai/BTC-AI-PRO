package expo.modules.btclocalanalysis;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.os.SystemClock;
import java.util.ArrayList;
import org.json.JSONObject;

/** Disposable Android process tests the exact new app-module clock provider.
 * No actual BTC app runtime, UI activation, market connection or publication. */
public final class StreamingClockInstrumentation extends Instrumentation {
    private boolean extended;
    @Override public void onCreate(Bundle b){super.onCreate(b);extended="true".equals(b.getString("extended"));start();}
    private void emit(String label,String row){Bundle b=new Bundle();b.putString("stream","\n"+label+" "+row+"\n");sendStatus(0,b);}
    private static void check(boolean v,String reason){if(!v)throw new IllegalStateException(reason);}
    private static int count(NtsStreamingProvider p,String kind)throws Exception{int n=0;for(String x:p.rawEvidence())if(kind.equals(new JSONObject(x).optString("kind")))n++;return n;}
    @Override public void onStart(){
        Bundle result=new Bundle();NtsStreamingProvider p=null;
        try{
            Context c=getTargetContext();check("org.btcaipro.ntsstreamlab".equals(c.getPackageName()),"isolated package mismatch");
            // Allow stock network to become validated before opening any time session.
            // Emulator startup may briefly lack the stock cached network time
            // despite validated IP. This is PRE-SESSION readiness only: no
            // NTS/market request, no forced OS refresh, no widened market gate.
            long end=SystemClock.elapsedRealtime()+120000L;android.net.ConnectivityManager cm=(android.net.ConnectivityManager)c.getSystemService(Context.CONNECTIVITY_SERVICE);
            String prior="",lastState="";long since=0,lastLog=0;boolean stable=false;
            while(SystemClock.elapsedRealtime()<end){
                android.net.Network n=cm.getActiveNetwork();android.net.NetworkCapabilities cap=n==null?null:cm.getNetworkCapabilities(n);
                String curr=n!=null&&cap!=null&&cap.hasCapability(android.net.NetworkCapabilities.NET_CAPABILITY_INTERNET)&&cap.hasCapability(android.net.NetworkCapabilities.NET_CAPABILITY_VALIDATED)?n.toString():"";
                long now=SystemClock.elapsedRealtime();String state=curr.isEmpty()?"no_validated_network":"validated_wait";
                if(!curr.equals(prior)){prior=curr;since=now;}else if(!curr.isEmpty()&&now-since>=10000){
                    // Stock cached network time is only a rejection comparator.
                    // Do not initiate a new request, adjust time, or start NTS
                    // until this independently required comparator is available.
                    try{
                        long nt=SystemClock.currentNetworkTimeClock().millis();
                        if(nt>=1500000000000L&&nt<=9999999999999L){
                            emit("NTS_STREAM_PREFLIGHT",new JSONObject().put("network",curr).put("elapsed",now).put("osTime",nt).toString());
                            stable=true;break;
                        }
                    }catch(RuntimeException notReady){state="cached_OS_unavailable:"+notReady.getClass().getSimpleName();}
                }
                if(!state.equals(lastState)||now-lastLog>=10000L){
                    emit("NTS_STREAM_PREFLIGHT_STATE",new JSONObject().put("state",state).put("elapsed",now).put("network",curr).toString());
                    lastState=state;lastLog=now;
                }
                Thread.sleep(250);
            }
            check(stable,"validated network or cached OS comparator not ready");p=new NtsStreamingProvider(c);check(extended?p.startLongStudy():p.start(),p.reason());
            ArrayList<NtsTimeLedger.Point> points=new ArrayList<>();long deadline=SystemClock.elapsedRealtime()+110000;
            boolean certified=false;long last=0;NtsFixedSessionStudy fixed=null;
            while(SystemClock.elapsedRealtime()<deadline){
                NtsTimeLedger.Bounds b=p.current();int accepted=count(p,"authenticated_sample");
                if(accepted<3)check(b==null,"authority before three samples");
                if(b!=null){if(!certified){certified=true;Thread.sleep(2L);}long e=SystemClock.elapsedRealtime();if(e-last>=1000){NtsTimeLedger.Point q=new NtsTimeLedger.Point(System.currentTimeMillis(),e);
                    if(extended&&fixed==null){
                        // Real native time-only proof, synthetic market session
                        // identifier; deterministic 20ms study margin selected
                        // BEFORE any point capture, no market access.
                        fixed=p.openFixedStudy(123L,q.wall,q.elapsed,20L);
                        check(fixed!=null,"fixed clock-only origin unavailable");
                    }
                    points.add(q);last=e;}}
                if(accepted>=5){check(certified&&b!=null,"no fresh certified interval");break;}
                check(!p.finished(),p.reason());Thread.sleep(100);
            }
            check(count(p,"authenticated_sample")==5&&count(p,"attempt")==5,"expected exact five prior samples");
            NtsTimeLedger.Hull hull=p.capture(points);check(hull!=null,"conservative point hull refused");
            for(NtsTimeLedger.Point q:points)emit("NTS_STREAM_POINT",new JSONObject().put("wall",q.wall).put("elapsed",q.elapsed).toString());
            emit("NTS_STREAM_HULL",new JSONObject().put("origin",hull.origin.elapsed).put("low",hull.bounds.low).put("high",hull.bounds.high).put("width",hull.bounds.high-hull.bounds.low).toString());
            if(extended){
                String proof=p.rollingProof(fixed,points,123L);
                check(proof!=null&&p.rollingProofCurrent(fixed,123L),"fixed clock-only current proof refused");
                emit("NTS_STREAM_ROLLING_PROOF",proof);
            }
            // Explicit app-owner cancellation while the native probe is between requests.
            p.close();check(p.current()==null,"owner stop didn't revoke reference");long stopBy=SystemClock.elapsedRealtime()+6500;while(!p.finished()&&SystemClock.elapsedRealtime()<stopBy)Thread.sleep(50);
            check(p.finished()&&count(p,"attempt")==5&&count(p,"authenticated_sample")==5,"late/extra attempt after close");
            for(String r:p.rawEvidence())emit("NTS_STREAM_RAW",r);
            for(String r:p.corroborationEvidence())emit("NTS_STREAM_OS",r);
            result.putString("stream","\nNTS_STREAM_CANCELED attempts=5 samples=5 ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){if(p!=null){String denied=p.denialEvidence();if(!denied.isEmpty())emit("NTS_STREAM_DENIAL",denied);p.close();for(String r:p.rawEvidence())emit("NTS_STREAM_RAW",r);for(String r:p.corroborationEvidence())emit("NTS_STREAM_OS",r);}result.putString("stream","\nNTS_STREAM_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);}
        finally{if(p!=null)p.close();}
    }
}
