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
public final class NtsSourceTurnoverInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.ntsrollinglab";
    private Activity a;private Object pane,provider;private Class<?> cls,pc;
    private int generation;private boolean claimed;private final AtomicBoolean alive=new AtomicBoolean(true);
    private String prefix,full;
    private int callId,segment;private long logBytes;
    private File segmentDir;
    private Object previousSocket,previousPane;
    private String turnoverKind="",originalNetwork="";
    private boolean sourceJoined,readerJoined,workerRevoked,uiCleared,ownerReleased;
    private long studyStart=-1L;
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
    boolean screenActive(){
        try{return alive.get()&&a!=null&&!a.isFinishing()&&a.getWindow().getDecorView().isAttachedToWindow()&&a.getWindow().getDecorView().getWindowVisibility()==View.VISIBLE;}
        catch(RuntimeException e){return false;}
    }
    String network(Context ctx){
        ConnectivityManager cm=(ConnectivityManager)ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
        Network n=cm.getActiveNetwork();NetworkCapabilities c=n==null?null:cm.getNetworkCapabilities(n);
        return n!=null&&c!=null&&c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)&&c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)?n.toString():"";
    }
    boolean sameNetwork(Context ctx){return !originalNetwork.isEmpty()&&originalNetwork.equals(network(ctx));}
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
        Class<?> lab=Class.forName("expo.modules.btclocalanalysis.NtsSourceTurnoverPortLab",true,ctx.getClassLoader());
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
                    studyStart=e.getLong("elapsed");global(e);
                }else if("source_turnover".equals(e.optString("event"))){
                    check(segment==1&&turnoverKind.isEmpty()&&e.optBoolean("sourceRevoked")&&sameNetwork(ctx),"actual source turnover marker");
                    turnoverKind=e.getString("kind");check("PLANNED_RETIREMENT".equals(turnoverKind)||"ACTUAL_FIXED_ESCAPE".equals(turnoverKind),"exact source turnover kind");global(e);
                }else if("study_end".equals(e.optString("event"))){
                    check(segment==2&&!turnoverKind.isEmpty()&&sameNetwork(ctx),"fresh second segment end");global(e);
                }
                return null;}
            if(m.getName().equals("revokeWorkerOwner"))return "true".equals(js("window.ntsRollingStop()",SystemClock.elapsedRealtime()+1000L));
            if(m.getName().equals("rateLimit")){method(cls,"pauseAfterRateLimit",long.class,long.class).invoke(pane,args[0],args[1]);return null;}
            throw new UnsupportedOperationException("unknown lab bridge");
        });
        try{return (Boolean)method(lab,"run",Object.class,driver,boolean.class,long.class).invoke(null,handoff,bridge,segment==1,0L);}
        catch(InvocationTargetException e){emit("NTS_ROLLING_REFUSED "+e.getCause());return false;}
    }
    void save(Context ctx,String name,String data)throws IOException{
        if(data==null)return;
        byte[] bytes=data.getBytes(StandardCharsets.UTF_8);if(bytes.length>12*1024*1024)throw new IOException("evidence cap");
        File dest=new File(segmentDir,name),tmp=new File(segmentDir,name+".tmp");
        try(FileOutputStream out=new FileOutputStream(tmp)){out.write(bytes);}
        if(!tmp.renameTo(dest))throw new IOException("evidence rename");
    }
    void closeSegment(Context ctx)throws Exception{
        try{save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);}finally{
            if(provider!=null){
                Thread sourceThread=(Thread)field(pc,"worker").get(provider);
                method(pc,"close").invoke(provider);
                if(sourceThread!=null)sourceThread.join(30000L);
                check(sourceThread!=null&&!sourceThread.isAlive(),"old authenticated source thread joined");sourceJoined=true;
                check(method(pc,"current").invoke(provider)==null,"old source revoked before owner release");
                save(ctx,"nts-source.json",new JSONObject().put("rows",new org.json.JSONArray((List<?>)method(pc,"rawEvidence").invoke(provider)))
                    .put("os",new org.json.JSONArray((List<?>)method(pc,"corroborationEvidence").invoke(provider))).toString());
                check(cleanupReceipt!=null&&cleanupReceipt.optBoolean("readerJoined")&&cleanupReceipt.optBoolean("workerOwnerRevoked")&&
                    !cleanupReceipt.optBoolean("timingFault")&&!cleanupReceipt.optBoolean("volumeFault"),"old transport and worker cleanup refused");
                readerJoined=cleanupReceipt.optBoolean("readerJoined");workerRevoked=cleanupReceipt.optBoolean("workerOwnerRevoked");
                check(!cleanupReceipt.optBoolean("networkEnded")&&!cleanupReceipt.optBoolean("controlledCut")&&sameNetwork(ctx),"not a wire recovery");
                provider=null;
            }
            // Destroy the actual old pane before releasing the original global
            // owner. A subsequent new pane cannot carry its old worker or UI.
            main(()->{a.setContentView(new android.widget.FrameLayout(a));uiCleared=!((View)pane).isAttachedToWindow()&&field(cls,"web").get(pane)==null;});
            check(uiCleared,"old WebView and display cleared before owner release");
            if(claimed){
                method(cls,"markRollingEnd",long.class).invoke(null,SystemClock.elapsedRealtime());
                ((AtomicBoolean)field(cls,"OWNER").get(null)).set(false);claimed=false;
            }
            ownerReleased=!((AtomicBoolean)field(cls,"OWNER").get(null)).get();
            global(new JSONObject().put("event","segment_released").put("segment",segment).put("point",point())
                .put("sourceJoined",sourceJoined).put("readerJoined",readerJoined).put("workerRevoked",workerRevoked).put("uiCleared",uiCleared).put("ownerReleased",ownerReleased).put("networkUnchanged",sameNetwork(ctx))
                .put("ready",false).put("publish",false));
        }
    }
    void runSegment(Context ctx,int which)throws Exception{
        segment=which;prefix=null;full=null;callId=0;logBytes=0;cleanupReceipt=null;
        sourceJoined=readerJoined=workerRevoked=uiCleared=ownerReleased=false;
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
        installObserver(SystemClock.elapsedRealtime()+5000L);
        check(call("warm","",SystemClock.elapsedRealtime()+90000L).getJSONObject("result").optBoolean("warm"),"actual lab worker warm");
        preflight(ctx);
        if(which==1)originalNetwork=network(ctx);check(sameNetwork(ctx),"same validated physical network");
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
        check(which==2||!turnoverKind.isEmpty(),"actual first source retirement missing");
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
        Context ctx=getTargetContext();
        check(!turnoverKind.isEmpty()&&provider==null&&!claimed&&screenActive()&&sameNetwork(ctx),"old source epoch not fully revoked");
        Class<?> policy=Class.forName("expo.modules.btclocalanalysis.NtsSourceTurnoverPolicy",true,ctx.getClassLoader());
        Class<?> kind=Class.forName(policy.getName()+"$Kind",true,ctx.getClassLoader());
        @SuppressWarnings({"rawtypes","unchecked"}) Object actualKind=Enum.valueOf((Class)kind,turnoverKind);
        JSONObject at=point();long now=at.getLong("elapsed"),rate=rate(now),quota=Math.max(quota(now),(Long)method(cls,"volumeWait",long.class,long.class).invoke(null,at.getLong("wall"),now));
        Object plan=method(policy,"plan",kind,int.class,long.class,long.class,long.class,boolean.class,boolean.class,boolean.class,boolean.class,boolean.class,boolean.class)
            .invoke(null,actualKind,0,now,rate,quota,sourceJoined,readerJoined,workerRevoked,uiCleared,ownerReleased,sameNetwork(ctx));
        check(plan!=null,"separate source renewal plan");long notBefore=field(plan.getClass(),"notBefore").getLong(plan);
        global(new JSONObject().put("event","source_renewal_plan").put("kind",turnoverKind).put("point",at).put("rateWait",rate).put("quotaWait",quota).put("notBefore",notBefore).put("ready",false).put("publish",false));
        while(screenActive()&&sameNetwork(ctx)&&SystemClock.elapsedRealtime()<notBefore)Thread.sleep(Math.min(1000L,Math.max(1L,notBefore-SystemClock.elapsedRealtime())));
        JSONObject taken=point();long e=taken.getLong("elapsed");boolean active=screenActive()&&sameNetwork(ctx)&&(Boolean)method(cls,"volumeReady",long.class).invoke(null,taken.getLong("wall"));
        long r=rate(e),q=quota(e);boolean ok=(Boolean)method(plan.getClass(),"take",long.class,boolean.class,long.class,long.class).invoke(plan,e,active,r,q);
        global(new JSONObject().put("event","source_renewal_take").put("point",taken).put("active",active).put("rateWaitAtTake",r).put("quotaWaitAtTake",q).put("taken",ok).put("networkUnchanged",sameNetwork(ctx)).put("ready",false).put("publish",false));
        check(ok,"separate source renewal take refused");check(!(Boolean)method(plan.getClass(),"take",long.class,boolean.class,long.class,long.class).invoke(plan,e,active,r,q),"single-use source renewal");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();Context ctx=getTargetContext();
        try{
            check(PKG.equals(ctx.getPackageName()),"target identity");
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);check(i!=null,"launcher");i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            a=startActivitySync(i);waitForIdleSync();
            cls=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,ctx.getClassLoader());
            runSegment(ctx,1);recover();runSegment(ctx,2);
            check(!turnoverKind.isEmpty()&&sameNetwork(ctx),"actual source turnover not witnessed");
            result.putString("stream","\nNTS_ANDROID_SOURCE_TURNOVER_PASS ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            if(segmentDir!=null)try{save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);}catch(Exception ignored){}
            e.printStackTrace();result.putString("stream","\nNTS_ANDROID_SOURCE_TURNOVER_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);
        }finally{
            alive.set(false);
            if(provider!=null)try{Thread t=(Thread)field(pc,"worker").get(provider);method(pc,"close").invoke(provider);if(t!=null)t.join(30000L);}catch(Exception ignored){}
            // On failed cleanup, do not release the owner for another attempt. The disposable process exits.
        }
    }
}
