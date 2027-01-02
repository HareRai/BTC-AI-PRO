package org.btcaipro.observerbootresearch;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Base64;
import android.view.View;
import android.webkit.WebView;
import android.widget.TextView;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import org.json.JSONObject;
import org.json.JSONTokener;

/** Separate disposable instrumentation for exact actual app module and local
 * Pyodide observer. No live risk worker, account/strategy or user installation. */
public final class NtsObserverBootInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.observerbootresearch";
    private Activity a;private Object pane;private Class<?> cls;private boolean discard;
    private int generation;private final AtomicBoolean alive=new AtomicBoolean(true);
    private int callId;private long logBytes;
    @Override public void onCreate(Bundle b){super.onCreate(b);discard=b!=null&&"true".equals(b.getString("discard"));start();}
    interface Work{void run()throws Exception;}
    void main(Work w)throws Exception{
        AtomicReference<Throwable> e=new AtomicReference<>();runOnMainSync(()->{try{w.run();}catch(Throwable t){e.set(t);}});
        if(e.get()!=null)throw new Exception(e.get());
    }
    static Field field(Class<?> c,String name)throws Exception{Field f=c.getDeclaredField(name);f.setAccessible(true);return f;}
    static Method method(Class<?> c,String name,Class<?>... types)throws Exception{Method m=c.getDeclaredMethod(name,types);m.setAccessible(true);return m;}
    void emit(String line){Bundle b=new Bundle();b.putString("stream","\n"+line+"\n");sendStatus(0,b);}
    void check(boolean value,String msg){if(!value)throw new IllegalStateException(msg);}
    boolean owner(){
        try{return alive.get()&&a!=null&&!a.isFinishing()&&((View)pane).isAttachedToWindow()&&((View)pane).getWindowVisibility()==View.VISIBLE&&
            field(cls,"generation").getInt(pane)==generation&&"".equals(field(cls,"riskDraft").get(pane));}
        catch(Exception e){return false;}
    }
    String js(String source,long deadline)throws Exception{
        CompletableFuture<String> f=new CompletableFuture<>();
        main(()->{if(!owner()||SystemClock.elapsedRealtime()>=deadline){f.complete(null);return;}
            ((WebView)field(cls,"web").get(pane)).evaluateJavascript(source,f::complete);});
        try{return f.get(Math.min(1000L,Math.max(1L,deadline-SystemClock.elapsedRealtime())),TimeUnit.MILLISECONDS);}
        catch(TimeoutException|ExecutionException e){return null;}
    }
    String source()throws Exception{
        try(InputStream in=getContext().getAssets().open("nts-rolling-page.js");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>65536)throw new IOException("test observer size");out.write(b,0,n);}return out.toString("UTF-8");
        }
    }
    // Only this disposable instrumentation installs the observer. If its
    // evaluateJavascript callback is lost, a READ-ONLY receipt probe may
    // confirm the SAME installation within the existing five-second bound.
    // Never execute the observer source twice or create another worker.
    static final String OBSERVER_NAMES="['ntsRollingBegin','ntsRollingPush','ntsRollingDispatch','ntsRollingReceipt','ntsRollingStop']";
    static final String OBSERVER_MARKER="__ntsRollingInstallReceipt";
    static String observerInstall(String script,String token){
        if(!token.matches("[0-9a-f-]{36}"))throw new IllegalArgumentException("receipt token");
        return "(()=>{const n="+OBSERVER_NAMES+
            ";if(Object.prototype.hasOwnProperty.call(window,'"+OBSERVER_MARKER+
            "')||n.some(k=>typeof window[k]!=='undefined'))return false;\n"+script+
            "\n;if(!n.every(k=>typeof window[k]==='function'))return false;"+
            "Object.defineProperty(window,'"+OBSERVER_MARKER+"',{value:'"+token+
            "',writable:false,configurable:false});return true;})()";
    }
    static String observerProbe(String token){
        if(!token.matches("[0-9a-f-]{36}"))throw new IllegalArgumentException("receipt token");
        return "(()=>{const n="+OBSERVER_NAMES+";return window."+OBSERVER_MARKER+
            "==='"+token+"'&&n.every(k=>typeof window[k]==='function');})()";
    }
    void installObserver(long deadline)throws Exception{
        final String token=java.util.UUID.randomUUID().toString();
        final String install=observerInstall(source(),token),probe=observerProbe(token);
        String first=js(install,deadline);
        // An intentional lost-ACK control on actual device, separate from
        // the ordinary path. Require real successful JS response FIRST.
        if(discard){check("true".equals(first),"synthetic discard control needs real initial receipt");first=null;}
        boolean confirmed=false;int probes=0,missing=0;
        // "null" is an observed JS response and is not the same as missing
        // Java callback. An explicit invalid install is always rejected.
        boolean possible=first==null||"true".equals(first);
        while(possible&&owner()&&SystemClock.elapsedRealtime()<deadline){
            String receipt=js(probe,deadline);probes++;
            if("true".equals(receipt)){confirmed=true;break;}
            if(receipt==null){missing++;continue;}
            break;
        }
        emit("NTS_PACKED_OBSERVER_INSTALL initial="+(first==null?"no_callback":("true".equals(first)?"true":"invalid"))+
            " read_only_probes="+probes+" missing="+missing+" confirmed="+confirmed+" owner="+owner()+" synthetic_discard="+discard);
        check(confirmed&&owner()&&SystemClock.elapsedRealtime()<=deadline,"actual packed observer hook");
    }
    private static long micros(){return SystemClock.elapsedRealtimeNanos()/1000L;}
    private static final class Event {
        final long elapsed,wall;final String value;
        Event(String v){elapsed=micros();wall=System.currentTimeMillis();value=v;}
    }
    Event jsEvent(String source,long deadline)throws Exception{return jsEvent(source,deadline,1000L);}
    Event jsEvent(String source,long deadline,long callbackBudget)throws Exception{
        CompletableFuture<Event> f=new CompletableFuture<>();
        main(()->{if(!owner()||SystemClock.elapsedRealtime()>=deadline){f.complete(null);return;}
            ((WebView)field(cls,"web").get(pane)).evaluateJavascript(source,v->f.complete(new Event(v)));});
        return f.get(Math.min(callbackBudget,Math.max(1L,deadline-SystemClock.elapsedRealtime())),TimeUnit.MILLISECONDS);
    }
    synchronized void audit(JSONObject record)throws Exception{
        byte[] bytes=(record.toString()+"\n").getBytes(StandardCharsets.UTF_8);
        if(logBytes+bytes.length>64L*1024L*1024L)throw new IOException("rolling raw audit cap");
        logBytes+=bytes.length;
        try(FileOutputStream out=new FileOutputStream(new File(getTargetContext().getFilesDir(),discard?"nts-hook-discard.jsonl":"nts-hook-ordinary.jsonl"),true)){out.write(bytes);}
    }
    JSONObject call(String mode,String raw,long until)throws Exception{
        int id=++callId;
        check(owner()&&SystemClock.elapsedRealtime()<until,"worker owner or deadline");
        String encoded=Base64.encodeToString(raw.getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP);
        final int count=(encoded.length()+32767)/32768;
        check(count<=512,"worker raw cap");
        String begin="window.ntsRollingBegin("+id+","+JSONObject.quote(mode)+")";
        Event begun="warm".equals(mode)?jsEvent(begin,until,10000L):null;
        check("true".equals("warm".equals(mode)?begun==null?null:begun.value:js(begin,until)),"worker begin");
        // Native raw envelope is staged in exact serial chunks. The prior
        // observation dispatch bracket begins AFTER staging, before worker
        // sees any of the newly issued input.
        main(()->{
            WebView web=(WebView)field(cls,"web").get(pane);
            for(int n=0;n<count;n++){
                if(!owner()||SystemClock.elapsedRealtime()>=until)return;
                String piece=encoded.substring(n*32768,Math.min(encoded.length(),(n+1)*32768));
                web.evaluateJavascript("window.ntsRollingPush("+id+","+n+","+count+","+JSONObject.quote(piece)+")",null);
            }
        });
        long before=micros(),wall=System.currentTimeMillis();
        Event dispatch=jsEvent("window.ntsRollingDispatch("+id+","+count+","+before+","+wall+")",until,"warm".equals(mode)?10000L:1000L);
        check(dispatch!=null&&"true".equals(dispatch.value),"actual worker dispatch");
        Event receipt=null;JSONObject result=null;int warmPollTimeouts=0;
        Exception pollFailure=null;
        try{
            while(owner()&&SystemClock.elapsedRealtime()<until){
                Event current;
                try{
                    // Warm-up is BEFORE the native clock source, socket,
                    // any public market request and any original market
                    // deadline. Allow the original 90s warm-up limit to
                    // absorb renderer start-up; retry ONLY a read of the
                    // same serial receipt, NEVER a worker dispatch.
                    current=jsEvent("window.ntsRollingReceipt("+id+")",until,"warm".equals(mode)?10000L:1000L);
                }catch(TimeoutException timeout){
                    if(!"warm".equals(mode)||!owner()||SystemClock.elapsedRealtime()>=until)throw timeout;
                    warmPollTimeouts++;
                    continue;
                }
                if(current!=null&&current.value!=null&&!"null".equals(current.value)){
                    Object value=new JSONTokener(current.value).nextValue();
                    if(value instanceof JSONObject){receipt=current;result=(JSONObject)value;break;}
                }
                Thread.sleep(2L);
            }
        }catch(Exception e){pollFailure=e;}
        JSONObject e=new JSONObject().put("id",id).put("mode",mode).put("raw",raw)
            .put("before_us",before).put("wall_before",wall)
            .put("after_us",receipt==null?micros():receipt.elapsed).put("wall_after",receipt==null?System.currentTimeMillis():receipt.wall)
            .put("warm_poll_timeouts",warmPollTimeouts).put("result",result==null?JSONObject.NULL:result);
        if(pollFailure!=null)e.put("poll_failure",pollFailure.getClass().getSimpleName());
        audit(e);
        if(pollFailure!=null)throw pollFailure;
        check(result!=null&&receipt!=null&&SystemClock.elapsedRealtime()<=until,"actual worker response expired");
        return e;
    }
    @Override public void onStart(){
        Bundle result=new Bundle();Context ctx=getTargetContext();
        try{
            check(PKG.equals(ctx.getPackageName()),"target identity");
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);check(i!=null,"launcher");i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            a=startActivitySync(i);waitForIdleSync();
            cls=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,ctx.getClassLoader());
            main(()->{pane=cls.getConstructor(Context.class).newInstance(a);a.setContentView((View)pane);generation=field(cls,"generation").getInt(pane);});
            long loaded=SystemClock.elapsedRealtime()+60000L;
            boolean ready=false;while(owner()&&SystemClock.elapsedRealtime()<loaded){
                AtomicBoolean value=new AtomicBoolean();main(()->value.set(field(cls,"ready").getBoolean(pane)));
                if(value.get()){ready=true;break;}Thread.sleep(100);
            }
            check(ready,"actual packed WebView not ready");
            installObserver(SystemClock.elapsedRealtime()+5000L);
            JSONObject warmed=call("warm","",SystemClock.elapsedRealtime()+90000L).getJSONObject("result");
            check(Boolean.TRUE.equals(warmed.opt("warm"))&&Boolean.FALSE.equals(warmed.opt("ready"))&&Boolean.FALSE.equals(warmed.opt("publish")),"actual lab worker warm");
            // This device test is offline and never invokes any source,
            // market, profile, risk, journal or strategy operation.
            check(callId==1&&owner(),"exact single worker warm receipt");
            check("true".equals(js("window.ntsRollingStop()",SystemClock.elapsedRealtime()+5000L)),"dispose exact observer worker");
            result.putString("stream","\nNTS_OBSERVER_BOOT_PASS discard="+discard+" warm_calls=1 ready=false publish=false\n");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            e.printStackTrace();result.putString("stream","\nNTS_OBSERVER_BOOT_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);
        }finally{alive.set(false);}
    }
}
