package org.btcaipro.ntsrollinglab;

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
public final class NtsRollingMarketInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.ntsrollinglab";
    private Activity a;private Object pane,provider;private Class<?> cls,pc;
    private int generation;private boolean claimed;private final AtomicBoolean alive=new AtomicBoolean(true);
    private String prefix,full;
    private int callId;private long logBytes;
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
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
        String first=js(install,deadline);boolean confirmed=false;int probes=0,missing=0;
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
            " read_only_probes="+probes+" missing="+missing+" confirmed="+confirmed+" owner="+owner());
        check(confirmed&&owner()&&SystemClock.elapsedRealtime()<=deadline,"actual packed observer hook");
    }
    void preflight(Context ctx)throws Exception{
        ConnectivityManager cm=(ConnectivityManager)ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
        long until=SystemClock.elapsedRealtime()+330000L;String prior="";long since=0;
        long w0=System.currentTimeMillis(),m0=SystemClock.elapsedRealtime();
        while(owner()&&SystemClock.elapsedRealtime()<until){
            long w=System.currentTimeMillis(),m=SystemClock.elapsedRealtime();
            check(w>=w0&&m>=m0&&Math.abs((w-w0)-(m-m0))<=10L,"preflight raw clock discontinuity");
            Network n=cm.getActiveNetwork();NetworkCapabilities c=n==null?null:cm.getNetworkCapabilities(n);
            String current=n!=null&&c!=null&&c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)&&c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)?n.toString():"";
            if(!current.equals(prior)){prior=current;since=m;}
            long phase=Math.floorMod(w,300000L);
            if(!current.isEmpty()&&m-since>=10000L&&((phase>=30000L&&phase<=36000L)||(phase>=90000L&&phase<=96000L))){
                try{long nt=SystemClock.currentNetworkTimeClock().millis();if(nt>=1500000000000L&&nt<=9999999999999L){emit("NTS_MARKET_PREFLIGHT network="+prior+" elapsed="+m+" rawWall="+w);return;}}
                catch(RuntimeException unavailable){/* no new external request */}
            }
            Thread.sleep(100L);
        }
        throw new IllegalStateException("validated network/stock comparator/window unavailable");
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
        try(FileOutputStream out=new FileOutputStream(new File(getTargetContext().getFilesDir(),"nts-rolling.jsonl"),true)){out.write(bytes);}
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
    String observe(String envelope,long until)throws Exception{
        JSONObject decoded=new JSONObject(envelope);String phase=decoded.getString("phase");
        if("prefix".equals(phase))prefix=envelope;else if("full".equals(phase))full=envelope;else return null;
        JSONObject result=call("initial",envelope,until).getJSONObject("result");
        emit("NTS_ROLLING_INITIAL "+result);return result.toString();
    }
    boolean continuation(Object handoff,Context ctx)throws Exception{
        Class<?> lab=Class.forName("expo.modules.btclocalanalysis.NtsRollingPortLab",true,ctx.getClassLoader());
        Class<?> driver=Class.forName(lab.getName()+"$Bridge",true,ctx.getClassLoader());
        Object bridge=Proxy.newProxyInstance(ctx.getClassLoader(),new Class[]{driver},(proxy,m,args)->{
            if(m.getName().equals("call"))return call((String)args[0],(String)args[1],(Long)args[2]);
            if(m.getName().equals("trace")){audit((JSONObject)args[0]);return null;}
            if(m.getName().equals("rateLimit")){method(cls,"pauseAfterRateLimit",long.class,long.class).invoke(pane,args[0],args[1]);return null;}
            throw new UnsupportedOperationException("unknown lab bridge");
        });
        try{return (Boolean)method(lab,"run",Object.class,driver).invoke(null,handoff,bridge);}
        catch(InvocationTargetException e){emit("NTS_ROLLING_REFUSED "+e.getCause());return false;}
    }
    void save(Context ctx,String name,String data)throws IOException{
        if(data==null)return;
        byte[] bytes=data.getBytes(StandardCharsets.UTF_8);if(bytes.length>12*1024*1024)throw new IOException("evidence cap");
        File dest=new File(ctx.getFilesDir(),name),tmp=new File(ctx.getFilesDir(),name+".tmp");
        try(FileOutputStream out=new FileOutputStream(tmp)){out.write(bytes);}
        if(!tmp.renameTo(dest))throw new IOException("evidence rename");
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
            check(call("warm","",SystemClock.elapsedRealtime()+90000L).getJSONObject("result").optBoolean("warm"),"actual lab worker warm");
            preflight(ctx);
            long now=SystemClock.elapsedRealtime();
            // Same original pane owner, quota/cooldown and volume isolation;
            // no bypass or retry for the disposable experiment.
            check(((Long)method(cls,"rateWait",long.class).invoke(null,now))==0L,"existing rate cooldown");
            check(((Long)method(cls,"rollingWait",long.class).invoke(null,now))==0L,"existing rolling cooldown");
            check(((List<?>)method(cls,"volumeSnapshot").invoke(null)).isEmpty(),"existing volume isolation");
            check((Boolean)method(cls,"volumeReady",long.class).invoke(null,System.currentTimeMillis()),"existing volume fence");
            check((Boolean)method(cls,"claim",long.class).invoke(null,now),"original native owner");claimed=true;
            pc=Class.forName("expo.modules.btclocalanalysis.NtsStreamingProvider",true,ctx.getClassLoader());
            Constructor<?> ctor=pc.getDeclaredConstructor(Context.class);ctor.setAccessible(true);provider=ctor.newInstance(ctx);
            check((Boolean)method(pc,"startLongStudy").invoke(provider),"native authenticated stream start");
            long warm=SystemClock.elapsedRealtime()+80000L;
            Object b=null;while(owner()&&SystemClock.elapsedRealtime()<warm&&!(Boolean)method(pc,"finished").invoke(provider)){
                b=method(pc,"current").invoke(provider);if(b!=null)break;Thread.sleep(100L);
            }
            check(b!=null,"native reference warmup: "+method(pc,"reason").invoke(provider));
            Thread.sleep(2L);
            Class<?> capture=Class.forName("expo.modules.btclocalanalysis.NtsInitialEvidenceCapture",true,ctx.getClassLoader());
            check((Boolean)method(capture,"awaitOpening",pc,BooleanSupplier.class).invoke(null,provider,(BooleanSupplier)this::owner),
                "safe pre-acquisition time window unavailable");
            method(cls,"markAcquisitionStart",long.class).invoke(null,SystemClock.elapsedRealtime());
            Class<?> gate=Class.forName(capture.getName()+"$Gate",true,ctx.getClassLoader());
            Class<?> rollingGate=Class.forName(capture.getName()+"$RollingGate",true,ctx.getClassLoader());
            Object bridge=Proxy.newProxyInstance(ctx.getClassLoader(),new Class[]{rollingGate},(proxy,m,args)->{
                if(m.getName().equals("continueSameConnection"))return continuation(args[0],ctx);
                if(m.getName().equals("observe"))return observe((String)args[0],(Long)args[1]);
                if(m.getName().equals("rateLimit")){method(cls,"pauseAfterRateLimit",long.class,long.class).invoke(pane,args[0],args[1]);return null;}
                throw new UnsupportedOperationException("unexpected gate method");
            });
            Constructor<?> c=capture.getDeclaredConstructor(pc,gate,BooleanSupplier.class);c.setAccessible(true);
            Object runner=c.newInstance(provider,bridge,(BooleanSupplier)this::owner);
            Object r=method(capture,"run").invoke(runner);
            boolean pass=field(r.getClass(),"conditionalBothEndpoints").getBoolean(r);
            int reads=field(r.getClass(),"reads").getInt(r);
            String reason=(String)field(r.getClass(),"reason").get(r);
            emit("NTS_MARKET_NATIVE reads="+reads+" pass="+pass+" reason="+reason);
            save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);
            check(pass&&reads==19&&prefix!=null&&full!=null,"actual isolated same-socket rolling proof refused");
            String rendered=js("typeof strategy==='undefined'?'':strategy.textContent",SystemClock.elapsedRealtime()+1000L);
            check(rendered!=null&&new JSONTokener(rendered).nextValue() instanceof String&&!rendered.contains("本分钟独立实时分析快照"),"no live strategy rendering");
            result.putString("stream","\nNTS_ANDROID_ROLLING_MARKET_PASS reads=19 ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            try{save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);}catch(Exception ignored){}
            if(provider!=null)try{emit("NTS_MARKET_REFERENCE "+method(pc,"reason").invoke(provider)+" "+method(pc,"denialEvidence").invoke(provider));}catch(Exception ignored){}
            e.printStackTrace();result.putString("stream","\nNTS_ANDROID_ROLLING_MARKET_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);
        }finally{
            alive.set(false);
            if(provider!=null)try{
                save(ctx,"nts-source.json",new JSONObject().put("rows",new org.json.JSONArray((List<?>)method(pc,"rawEvidence").invoke(provider)))
                    .put("os",new org.json.JSONArray((List<?>)method(pc,"corroborationEvidence").invoke(provider))).toString());
            }catch(Exception ignored){}
            if(provider!=null)try{method(pc,"close").invoke(provider);}catch(Exception ignored){}
            if(claimed)try{method(cls,"markRollingEnd",long.class).invoke(null,SystemClock.elapsedRealtime());((AtomicBoolean)field(cls,"OWNER").get(null)).set(false);}catch(Exception ignored){}
        }
    }
}
