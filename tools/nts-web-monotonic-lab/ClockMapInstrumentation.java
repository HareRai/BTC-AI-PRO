package org.btcaipro.clockmaplab;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import org.json.JSONObject;
import org.json.JSONTokener;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Actual local WebView page and separate Web Worker relative timestamps,
 * measured with actual Android elapsedRealtimeNanos pre/post bracket.
 * No network, NTS source, market or strategy. All attempts logged. */
public final class ClockMapInstrumentation extends Instrumentation {
    private ClockMapActivity a;
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
    private static long micros(){return SystemClock.elapsedRealtimeNanos()/1000L;}
    private void log(JSONObject r){Bundle b=new Bundle();b.putString("stream","\nCLOCK_MAP_RAW "+r.toString()+"\n");sendStatus(0,b);}
    private static final class Event {
        final long elapsed,wall;final String value;
        Event(String value){elapsed=micros();wall=System.currentTimeMillis();this.value=value;}
    }
    private Event js(String script,long until)throws Exception{
        CompletableFuture<Event> v=new CompletableFuture<>();
        runOnMainSync(()->a.web.evaluateJavascript(script,value->v.complete(new Event(value))));
        return v.get(Math.min(1000,Math.max(1,until-SystemClock.elapsedRealtime())),TimeUnit.MILLISECONDS);
    }
    private void probe(String kind,int id,String phase)throws Exception{
        // Both Java clocks sampled immediately before issuing native call.
        // No selection or retry based on observed width.
        long b=micros(),w=System.currentTimeMillis(),until=SystemClock.elapsedRealtime()+1000L;
        Event e=null;
        if("page".equals(kind))e=js("window.clockLabPage("+id+")",until);
        else{
            Event ack=js("window.clockLabWorker("+id+")",until);
            if(!"true".equals(ack.value))throw new IllegalStateException("worker request");
            while(SystemClock.elapsedRealtime()<until){
                e=js("window.clockLabReceipt("+id+")",until);
                if(e.value!=null&&!"null".equals(e.value))break;
                Thread.sleep(2);
            }
        }
        JSONObject r=new JSONObject().put("kind",kind).put("phase",phase).put("id",id)
            .put("before_us",b).put("wall_before",w)
            .put("after_us",e==null?micros():e.elapsed).put("wall_after",e==null?System.currentTimeMillis():e.wall);
        if(e==null||e.value==null||"null".equals(e.value)){log(r.put("status","no response"));throw new IllegalStateException("probe unavailable");}
        Object decoded=new JSONTokener(e.value).nextValue();
        if(!(decoded instanceof JSONObject)){log(r.put("status","bad response"));throw new IllegalStateException("probe shape");}
        JSONObject x=(JSONObject)decoded;
        r.put("status","measured").put("web",x);
        log(r);
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try{
            android.net.ConnectivityManager cm=(android.net.ConnectivityManager)getTargetContext().getSystemService(android.content.Context.CONNECTIVITY_SERVICE);
            long offlineEnd=SystemClock.elapsedRealtime()+10000L;
            while(cm.getActiveNetwork()!=null&&SystemClock.elapsedRealtime()<offlineEnd)Thread.sleep(100L);
            if(cm.getActiveNetwork()!=null)throw new IllegalStateException("offline lab network active");
            Intent i=new Intent(getTargetContext(),ClockMapActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            a=(ClockMapActivity)startActivitySync(i);waitForIdleSync();
            long until=SystemClock.elapsedRealtime()+30000L;boolean warmed=false;
            while(SystemClock.elapsedRealtime()<until){
                Event e=js("window.clockLabWarm?.()===true",until);
                if("true".equals(e.value)){warmed=true;break;}Thread.sleep(100);
            }
            if(!warmed)throw new IllegalStateException("real WebView/worker unavailable");
            for(String phase:new String[]{"calibrate","observe"}){
                for(String kind:new String[]{"page","worker"}){
                    for(int n=0;n<("calibrate".equals(phase)?16:3);n++){probe(kind,("observe".equals(phase)?100:0)+("worker".equals(kind)?40:0)+n,phase);Thread.sleep(75);}
                }
            }
            result.putString("stream","\nCLOCK_MAP_COMPLETE samples=38 no_market=true ready=false publish=false\n");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nCLOCK_MAP_REFUSED "+e.getClass().getSimpleName()+":"+e.getMessage()+" ready=false publish=false\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
