package org.btcaipro.ntslab;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.LinkProperties;
import android.os.Bundle;
import android.os.SystemClock;
import org.json.JSONObject;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

/** Isolated disposable APK; not BTC AI Pro, no market or strategy. */
public final class NtsInstrumentation extends Instrumentation {
    private static native String nativeSeries();
    private static final String PKG="org.btcaipro.ntslab";
    @Override public void onCreate(Bundle args){super.onCreate(args);start();}
    private static void require(boolean ok,String reason){if(!ok)throw new IllegalStateException(reason);}
    private void emit(String label,String row){Bundle b=new Bundle();b.putString("stream","\n"+label+" "+row+"\n");sendStatus(0,b);}
    private void emitClock(String phase,String network)throws Exception{
        long a=SystemClock.elapsedRealtimeNanos(),w0=System.currentTimeMillis();
        JSONObject j=new JSONObject().put("phase",phase).put("boot0_ns",a).put("w0_ms",w0).put("network_id",network);
        try{j.put("os_network_ms",SystemClock.currentNetworkTimeClock().millis());}catch(Exception e){j.put("os_network_error",e.getClass().getSimpleName());}
        long w1=System.currentTimeMillis(),b=SystemClock.elapsedRealtimeNanos();
        emit("NTS_APP_CLOCK",j.put("boot1_ns",b).put("w1_ms",w1).toString());
    }
    private static String usableNetwork(ConnectivityManager cm){
        Network n=cm.getActiveNetwork();if(n==null)return "";
        NetworkCapabilities c=cm.getNetworkCapabilities(n);LinkProperties p=cm.getLinkProperties(n);
        if(c==null||p==null||p.getInterfaceName()==null||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED))return "";
        return n.toString()+":"+p.getInterfaceName();
    }
    private String stable(ConnectivityManager cm)throws Exception{
        long end=SystemClock.elapsedRealtime()+45000,since=0;String prev="";
        while(SystemClock.elapsedRealtime()<end){
            String curr=usableNetwork(cm);long now=SystemClock.elapsedRealtime();
            if(!curr.equals(prev)){prev=curr;since=now;emit("NTS_APP_NETWORK",new JSONObject().put("elapsed_ms",now).put("network",curr).toString());}
            else if(!curr.isEmpty()&&now-since>=10000&&now<end)return curr;
            Thread.sleep(250);
        }
        throw new IllegalStateException("no stable actual app default network");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        ConnectivityManager manager=null;ConnectivityManager.NetworkCallback callback=null;
        AtomicBoolean observing=new AtomicBoolean(false),broken=new AtomicBoolean(false);
        AtomicReference<String> expected=new AtomicReference<>("");
        try{
            Context ctx=getTargetContext();require(PKG.equals(ctx.getPackageName()),"disposable package mismatch");
            ConnectivityManager cm=(ConnectivityManager)ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            require(cm!=null,"connectivity manager unavailable");manager=cm;
            callback=new ConnectivityManager.NetworkCallback(){
                @Override public void onAvailable(Network n){if(observing.get()&&!expected.get().startsWith(n.toString()+":"))broken.set(true);}
                @Override public void onLost(Network n){if(observing.get())broken.set(true);}
                @Override public void onCapabilitiesChanged(Network n,NetworkCapabilities c){if(observing.get()&&(!expected.get().startsWith(n.toString()+":")||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)))broken.set(true);}
                @Override public void onLinkPropertiesChanged(Network n,LinkProperties p){if(observing.get()&&!expected.get().equals(n.toString()+":"+p.getInterfaceName()))broken.set(true);}
            };cm.registerDefaultNetworkCallback(callback);
            String net=stable(cm);expected.set(net);observing.set(true);
            System.loadLibrary("ntsauthoritylab");
            require(net.equals(usableNetwork(cm)),"network changed before native probe");
            emitClock("before",net);
            String raw=nativeSeries();require(raw!=null&&raw.length()<=65000,"native receipt unavailable or oversized");
            emitClock("after",usableNetwork(cm));
            String[] lines=raw.trim().split("\\r?\\n");int attempts=0,samples=0;
            for(String line:lines){emit("NTS_APP_RAW",line);JSONObject row=new JSONObject(line);String kind=row.optString("kind");if("attempt".equals(kind))attempts++;if("authenticated_sample".equals(kind)&&row.optBoolean("authenticated",false))samples++;}
            require(!broken.get()&&net.equals(usableNetwork(cm)),"network changed during native probe");
            require(attempts==5&&samples==5&&lines.length==12,"native probe refused or incomplete");
            result.putString("stream","\nNTS_APP_ACQUISITION_COMPLETE attempts=5 ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){result.putString("stream","\nNTS_APP_ACQUISITION_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);}
        finally{observing.set(false);if(manager!=null&&callback!=null)try{manager.unregisterNetworkCallback(callback);}catch(Exception ignored){}}
    }
}
