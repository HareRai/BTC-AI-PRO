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
public final class NtsLongReconnectInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.ntsrollinglab";
    private Activity a;private Object pane,provider;private Class<?> cls,pc;
    private int generation;private boolean claimed;private final AtomicBoolean alive=new AtomicBoolean(true);
    private String prefix,full;
    private int callId,segment;private long logBytes;
    private File segmentDir;
    private Object previousSocket,previousPane;
    private boolean networkCut;
    private long studyStart=-1L,studyTarget=-1L;
    private JSONObject cleanupReceipt;
    private static JSONObject point()throws Exception{return new JSONObject().put("wall",System.currentTimeMillis()).put("elapsed",SystemClock.elapsedRealtime());}
    void global(JSONObject value)throws Exception{
        byte[] data=(value.toString()+"\n").getBytes(StandardCharsets.UTF_8);
        check(data.length<65536,"bounded reconnect receipt");
        try(FileOutputStream out=new FileOutputStream(new File(getTargetContext().getFilesDir(),"nts-reconnect.jsonl"),true)){out.write(data);}
    }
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
        try(InputStream in=getContext().getAssets().open("nts-reconnect-page.js");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>65536)throw new IOException("test observer size");out.write(b,0,n);}return out.toString("UTF-8");
        }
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
        if(logBytes+bytes.length>512L*1024L*1024L)throw new IOException("rolling raw audit cap");
        logBytes+=bytes.length;
        try(FileOutputStream out=new FileOutputStream(new File(segmentDir,"nts-rolling.jsonl"),true)){out.write(bytes);}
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
        Class<?> lab=Class.forName("expo.modules.btclocalanalysis.NtsLongReconnectPortLab",true,ctx.getClassLoader());
        Class<?> driver=Class.forName(lab.getName()+"$Bridge",true,ctx.getClassLoader());
        Object actualSocket=field(handoff.getClass(),"transport").get(handoff);
        check(actualSocket!=null&&actualSocket!=previousSocket,"fresh actual socket object");
        previousSocket=actualSocket;
        Object bridge=Proxy.newProxyInstance(ctx.getClassLoader(),new Class[]{driver},(proxy,m,args)->{
            if(m.getName().equals("call"))return call((String)args[0],(String)args[1],(Long)args[2]);
            if(m.getName().equals("trace")){JSONObject e=(JSONObject)args[0];audit(e);
                if("cleanup".equals(e.optString("event")))cleanupReceipt=e;
                if("study_start".equals(e.optString("event"))){
                    check(segment==1&&studyStart<0L,"unique actual study start");
                    studyStart=e.getLong("elapsed");studyTarget=studyStart+7200000L;global(e);
                }else if("study_end".equals(e.optString("event"))){
                    check(segment==2&&studyTarget>=0L&&e.getLong("elapsed")>=studyTarget&&e.getLong("elapsed")<=studyTarget+10000L,"actual strict study end");
                    global(e);
                }
                return null;}
            if(m.getName().equals("revokeWorkerOwner"))return "true".equals(js("window.ntsRollingStop()",SystemClock.elapsedRealtime()+1000L));
            if(m.getName().equals("cutReady"))return awaitActualCut(ctx,(Long)args[0],(Long)args[1]);
            if(m.getName().equals("rateLimit")){method(cls,"pauseAfterRateLimit",long.class,long.class).invoke(pane,args[0],args[1]);return null;}
            throw new UnsupportedOperationException("unknown lab bridge");
        });
        try{return (Boolean)method(lab,"run",Object.class,driver,boolean.class,long.class).invoke(null,handoff,bridge,segment==1,segment==1?0L:studyTarget);}
        catch(InvocationTargetException e){emit("NTS_ROLLING_REFUSED "+e.getCause());return false;}
    }
    void save(Context ctx,String name,String data)throws IOException{
        if(data==null)return;
        byte[] bytes=data.getBytes(StandardCharsets.UTF_8);if(bytes.length>12*1024*1024)throw new IOException("evidence cap");
        File dest=new File(segmentDir,name),tmp=new File(segmentDir,name+".tmp");
        try(FileOutputStream out=new FileOutputStream(tmp)){out.write(bytes);}
        if(!tmp.renameTo(dest))throw new IOException("evidence rename");
    }
    boolean awaitActualCut(Context ctx,long wall,long elapsed)throws Exception{
        check(segment==1&&!networkCut&&owner(),"single actual controlled cut");
        ConnectivityManager cm=(ConnectivityManager)ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
        Network old=cm.getActiveNetwork();
        NetworkCapabilities oldCaps=old==null?null:cm.getNetworkCapabilities(old);
        check(old!=null&&oldCaps!=null&&oldCaps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED),"actual connected cut origin");
        JSONObject before=point();
        check(before.getLong("elapsed")>=elapsed&&before.getLong("elapsed")-elapsed<=1000L&&
              Math.abs((before.getLong("wall")-wall)-(before.getLong("elapsed")-elapsed))<=10L,"actual cut receipt");
        global(new JSONObject().put("event","cut_request").put("point",before).put("network",old.toString())
            .put("ready",false).put("publish",false));
        emit("NTS_RECONNECT_CUT_READY"); // host toggles its disposable emulator, not user device
        long until=SystemClock.elapsedRealtime()+20000L;
        while(owner()&&SystemClock.elapsedRealtime()<until){
            Network n=cm.getActiveNetwork();NetworkCapabilities c=n==null?null:cm.getNetworkCapabilities(n);
            boolean disconnected=n==null||c==null||!c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
            String reason=(String)method(pc,"reason").invoke(provider);
            boolean sourceRevoked=method(pc,"current").invoke(provider)==null;
            if(disconnected&&sourceRevoked&&("network lost".equals(reason)||"network revoked".equals(reason)||
                    "network capability revoked".equals(reason)||"network generation changed".equals(reason))){
                JSONObject after=point();check(after.getLong("elapsed")>=before.getLong("elapsed")&&
                    Math.abs((after.getLong("wall")-before.getLong("wall"))-(after.getLong("elapsed")-before.getLong("elapsed")))<=10L,"cut clock continuity");
                global(new JSONObject().put("event","actual_network_lost").put("point",after)
                    .put("sourceReason",reason).put("validatedDefault",false).put("sourceRevoked",true)
                    .put("ready",false).put("publish",false));networkCut=true;return true;
            }
            Thread.sleep(50L);
        }
        return false;
    }
    void closeSegment(Context ctx)throws Exception{
        try{save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);}finally{
            if(provider!=null){
                Thread sourceThread=(Thread)field(pc,"worker").get(provider);
                method(pc,"close").invoke(provider);
                if(sourceThread!=null)sourceThread.join(30000L);
                check(sourceThread!=null&&!sourceThread.isAlive(),"old authenticated source thread joined");
                save(ctx,"nts-source.json",new JSONObject().put("rows",new org.json.JSONArray((List<?>)method(pc,"rawEvidence").invoke(provider)))
                    .put("os",new org.json.JSONArray((List<?>)method(pc,"corroborationEvidence").invoke(provider))).toString());
                check(cleanupReceipt!=null&&cleanupReceipt.optBoolean("readerJoined")&&cleanupReceipt.optBoolean("workerOwnerRevoked")&&
                    !cleanupReceipt.optBoolean("timingFault")&&!cleanupReceipt.optBoolean("volumeFault"),"old transport and worker cleanup refused");
                provider=null;
            }
            if(claimed){
                method(cls,"markRollingEnd",long.class).invoke(null,SystemClock.elapsedRealtime());
                ((AtomicBoolean)field(cls,"OWNER").get(null)).set(false);claimed=false;
            }
            global(new JSONObject().put("event","segment_released").put("segment",segment).put("point",point())
                .put("sourceJoined",provider==null).put("ownerReleased",!((AtomicBoolean)field(cls,"OWNER").get(null)).get())
                .put("ready",false).put("publish",false));
        }
    }
    void runSegment(Context ctx,int which)throws Exception{
        segment=which;prefix=null;full=null;callId=0;logBytes=0;cleanupReceipt=null;
        segmentDir=new File(ctx.getFilesDir(),"reconnect-segment-"+which);
        check(segmentDir.mkdir(),"fresh isolated segment directory");
        main(()->{Object old=pane;pane=cls.getConstructor(Context.class).newInstance(a);a.setContentView((View)pane);
            generation=field(cls,"generation").getInt(pane);
            check(old==null||old!=pane,"fresh actual pane");
            if(old!=null)check(field(cls,"web").get(old)==null,"old WebView detached/destroyed");
        });
        previousPane=pane;
        long loaded=SystemClock.elapsedRealtime()+60000L;
        boolean ready=false;while(owner()&&SystemClock.elapsedRealtime()<loaded){AtomicBoolean value=new AtomicBoolean();main(()->value.set(field(cls,"ready").getBoolean(pane)));if(value.get()){ready=true;break;}Thread.sleep(100);}
        check(ready,"actual packed WebView not ready");
        check("true".equals(js(source()+"\ntrue",SystemClock.elapsedRealtime()+5000L)),"actual packed observer hook");
        check(call("warm","",SystemClock.elapsedRealtime()+90000L).getJSONObject("result").optBoolean("warm"),"actual lab worker warm");
        preflight(ctx);
        long now=SystemClock.elapsedRealtime();
        check(((Long)method(cls,"rateWait",long.class).invoke(null,now))==0L,"existing rate cooldown");
        check(((Long)method(cls,"rollingWait",long.class).invoke(null,now))==0L,"existing rolling cooldown");
        check(((List<?>)method(cls,"volumeSnapshot").invoke(null)).isEmpty(),"existing volume isolation");
        check((Boolean)method(cls,"volumeReady",long.class).invoke(null,System.currentTimeMillis()),"existing volume fence");
        check((Boolean)method(cls,"claim",long.class).invoke(null,now),"original native owner");claimed=true;
        pc=Class.forName("expo.modules.btclocalanalysis.NtsStreamingProvider",true,ctx.getClassLoader());
        Constructor<?> ctor=pc.getDeclaredConstructor(Context.class);ctor.setAccessible(true);provider=ctor.newInstance(ctx);
        check((Boolean)method(pc,"startLongStudy").invoke(provider),"native authenticated stream start");
        long warm=SystemClock.elapsedRealtime()+80000L;Object b=null;
        while(owner()&&SystemClock.elapsedRealtime()<warm&&!(Boolean)method(pc,"finished").invoke(provider)){
            b=method(pc,"current").invoke(provider);if(b!=null)break;Thread.sleep(100L);}
        check(b!=null,"native reference warmup");
        Thread.sleep(2L);
        Class<?> capture=Class.forName("expo.modules.btclocalanalysis.NtsInitialEvidenceCapture",true,ctx.getClassLoader());
        JSONObject waiting=point();
        check((Boolean)method(capture,"awaitOpening",pc,BooleanSupplier.class).invoke(null,provider,(BooleanSupplier)this::owner),"safe pre-acquisition window");
        JSONObject opening=point();
        global(new JSONObject().put("event","acquisition").put("segment",segment).put("waitStart",waiting).put("point",opening)
            .put("ready",false).put("publish",false));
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
        Object r=method(capture,"run").invoke(c.newInstance(provider,bridge,(BooleanSupplier)this::owner));
        boolean pass=field(r.getClass(),"conditionalBothEndpoints").getBoolean(r);
        int reads=field(r.getClass(),"reads").getInt(r);
        global(new JSONObject().put("event","segment_result").put("segment",segment).put("reads",reads)
            .put("passed",pass).put("point",point()).put("reason",field(r.getClass(),"reason").get(r))
            .put("ready",false).put("publish",false));
        check(pass&&reads==19&&prefix!=null&&full!=null,"actual segment refused");
        String rendered=js("typeof strategy==='undefined'?'':strategy.textContent",SystemClock.elapsedRealtime()+1000L);
        check(rendered!=null&&new JSONTokener(rendered).nextValue() instanceof String&&!rendered.contains("本分钟独立实时分析快照"),"no live strategy rendering");
        closeSegment(ctx);
    }
    long rate(long now)throws Exception{return (Long)method(cls,"rateWait",long.class).invoke(null,now);}
    long quota(long now)throws Exception{
        Class<?> policy=Class.forName("expo.modules.btclocalanalysis.ClosedPairPolicy",true,getTargetContext().getClassLoader());
        Object q=field(policy,"PUBLIC_QUOTA").get(null);
        return Math.max((Long)method(cls,"rollingWait",long.class).invoke(null,now),
            (Long)method(q.getClass(),"remaining",long.class).invoke(q,now));
    }
    void recover()throws Exception{
        check(networkCut&&provider==null&&!claimed&&owner(),"old session not fully revoked");
        Class<?> policy=Class.forName("expo.modules.btclocalanalysis.RollingReconnectPolicy",true,getTargetContext().getClassLoader());
        Class<?> cause=Class.forName(policy.getName()+"$Cause",true,getTargetContext().getClassLoader());
        @SuppressWarnings({"rawtypes","unchecked"}) Object network=Enum.valueOf((Class)cause,"NETWORK");
        JSONObject at=point();long now=at.getLong("elapsed");
        long rate=rate(now),quota=Math.max(quota(now),(Long)method(cls,"volumeWait",long.class,long.class).invoke(null,at.getLong("wall"),now));
        Object plan=method(policy,"plan",cause,int.class,long.class,long.class,long.class).invoke(null,network,0,now,rate,quota);
        check(plan!=null,"original reconnect policy plan");
        long notBefore=field(plan.getClass(),"notBefore").getLong(plan);int attempt=field(plan.getClass(),"attempt").getInt(plan);
        global(new JSONObject().put("event","reconnect_plan").put("point",at).put("cause","NETWORK").put("used",0)
            .put("rateWait",rate).put("quotaWait",quota).put("notBefore",notBefore).put("attempt",attempt).put("ready",false).put("publish",false));
        while(owner()&&SystemClock.elapsedRealtime()<notBefore){Thread.sleep(Math.min(1000L,Math.max(1L,notBefore-SystemClock.elapsedRealtime())));}
        JSONObject taken=point();long e=taken.getLong("elapsed");
        boolean active=owner()&&(Boolean)method(cls,"volumeReady",long.class).invoke(null,taken.getLong("wall"));
        long r=rate(e),q=quota(e);
        boolean ok=(Boolean)method(plan.getClass(),"take",long.class,boolean.class,long.class,long.class).invoke(plan,e,active,r,q);
        global(new JSONObject().put("event","reconnect_take").put("point",taken).put("active",active).put("rateWaitAtTake",r)
            .put("quotaWaitAtTake",q).put("taken",ok).put("ready",false).put("publish",false));
        check(ok,"original reconnect take refused");
        check(!(Boolean)method(plan.getClass(),"take",long.class,boolean.class,long.class,long.class).invoke(plan,e,active,r,q),"single-use original retry");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();Context ctx=getTargetContext();
        try{
            check(PKG.equals(ctx.getPackageName()),"target identity");
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);check(i!=null,"launcher");i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            a=startActivitySync(i);waitForIdleSync();
            cls=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,ctx.getClassLoader());
            runSegment(ctx,1);recover();runSegment(ctx,2);
            check(networkCut,"actual controlled network cut not witnessed");
            result.putString("stream","\nNTS_ANDROID_LONG_RECONNECT_PASS ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            if(segmentDir!=null)try{save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);}catch(Exception ignored){}
            e.printStackTrace();result.putString("stream","\nNTS_ANDROID_LONG_RECONNECT_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);
        }finally{
            alive.set(false);
            if(provider!=null)try{Thread t=(Thread)field(pc,"worker").get(provider);method(pc,"close").invoke(provider);if(t!=null)t.join(30000L);}catch(Exception ignored){}
            if(claimed)try{method(cls,"markRollingEnd",long.class).invoke(null,SystemClock.elapsedRealtime());((AtomicBoolean)field(cls,"OWNER").get(null)).set(false);}catch(Exception ignored){}
        }
    }
}
