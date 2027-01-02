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
import android.view.View;
import android.webkit.WebView;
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
    private static final String LAB_PROFILE="{\"capital\":\"20000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private Activity a;private Object pane,provider,privateChannel;private Class<?> cls,pc,channelType;
    private Object oldPrivateChannel;private int profileRevision;
    private int generation;private boolean claimed;private volatile BooleanSupplier nativeActive;private CompletableFuture<Boolean> buttonDone;private final AtomicBoolean alive=new AtomicBoolean(true);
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
            field(cls,"generation").getInt(pane)==generation&&LAB_PROFILE.equals(field(cls,"riskDraft").get(pane))&&(nativeActive==null||nativeActive.getAsBoolean());}
        catch(Exception e){return false;}
    }
    String js(String source,long deadline)throws Exception{
        CompletableFuture<String> f=new CompletableFuture<>();
        main(()->{if(!owner()||SystemClock.elapsedRealtime()>=deadline){f.complete(null);return;}
            ((WebView)field(cls,"web").get(pane)).evaluateJavascript(source,f::complete);});
        try{return f.get(Math.min(1000L,Math.max(1L,deadline-SystemClock.elapsedRealtime())),TimeUnit.MILLISECONDS);}
        catch(TimeoutException|ExecutionException e){return null;}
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
    synchronized void audit(JSONObject record)throws Exception{
        byte[] bytes=(record.toString()+"\n").getBytes(StandardCharsets.UTF_8);
        if(logBytes+bytes.length>512L*1024L*1024L)throw new IOException("rolling raw audit cap");
        logBytes+=bytes.length;
        try(FileOutputStream out=new FileOutputStream(new File(segmentDir,"nts-rolling.jsonl"),true)){out.write(bytes);}
    }
    JSONObject call(String mode,String raw,long until)throws Exception{
        int id=++callId;
        check(owner()&&privateChannel!=null&&SystemClock.elapsedRealtime()<until,"private worker owner or deadline");
        JSONObject receipt=(JSONObject)channelType.getMethod("call",String.class,String.class,int.class,int.class,long.class)
            .invoke(privateChannel,mode,raw,profileRevision,generation,until);
        check(receipt!=null&&receipt.length()==5&&receipt.getLong("after_us")>=receipt.getLong("before_us")
            &&receipt.getLong("wall_after")>=receipt.getLong("wall_before"),"native private MessagePort receipt shape");
        JSONObject r=receipt.getJSONObject("result");
        JSONObject e=new JSONObject().put("id",id).put("mode",mode).put("raw",raw)
            .put("before_us",receipt.getLong("before_us")).put("wall_before",receipt.getLong("wall_before"))
            .put("after_us",receipt.getLong("after_us")).put("wall_after",receipt.getLong("wall_after"))
            .put("warm_poll_timeouts",0).put("result",r);
        if("configure_explicit".equals(mode))e.put("revision",profileRevision).put("owner_generation",generation);
        audit(e);
        check(owner()&&SystemClock.elapsedRealtime()<=until&&Boolean.FALSE.equals(r.opt("ready"))&&Boolean.FALSE.equals(r.opt("publish")),"actual private original worker deadline or readiness");
        return e;
    }
    boolean revokePrivate()throws Exception{
        if(privateChannel==null)return false;
        boolean finished=Boolean.TRUE.equals(channelType.getMethod("closeAndAwait",long.class).invoke(privateChannel,SystemClock.elapsedRealtime()+5000L));
        if(finished){oldPrivateChannel=privateChannel;privateChannel=null;}
        return finished;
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
            if(m.getName().equals("revokeWorkerOwner"))return revokePrivate();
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
        }
    }
    void recordReleased(Context ctx)throws Exception{
            ownerReleased=!((AtomicBoolean)field(cls,"OWNER").get(null)).get();claimed=!ownerReleased;
            check(ownerReleased&&sourceJoined&&readerJoined&&workerRevoked&&uiCleared,"original poll owner released only after all cleanup");
            global(new JSONObject().put("event","segment_released").put("segment",segment).put("point",point())
                .put("sourceJoined",sourceJoined).put("readerJoined",readerJoined).put("workerRevoked",workerRevoked).put("uiCleared",uiCleared).put("ownerReleased",ownerReleased).put("networkUnchanged",sameNetwork(ctx))
                .put("ready",false).put("publish",false));
    }
    void buttonProof(JSONObject e)throws Exception{
        try(FileOutputStream out=new FileOutputStream(new File(getTargetContext().getFilesDir(),"nts-button-path.jsonl"),true)){
            out.write((e.toString()+"\n").getBytes(StandardCharsets.UTF_8));
        }
    }
    void runSegment(Context ctx,int which)throws Exception{
        segment=which;prefix=null;full=null;callId=0;logBytes=0;cleanupReceipt=null;nativeActive=null;buttonDone=new CompletableFuture<>();
        sourceJoined=readerJoined=workerRevoked=uiCleared=ownerReleased=false;
        segmentDir=new File(ctx.getFilesDir(),"reconnect-segment-"+which);
        check(segmentDir.mkdir(),"fresh isolated segment directory");
        main(()->{Object old=pane;pane=cls.getConstructor(Context.class).newInstance(a);a.setContentView((View)pane);
            check(old==null||old!=pane,"fresh actual pane");
            if(old!=null)check(field(cls,"web").get(old)==null,"old WebView detached/destroyed");
        });
        previousPane=pane;
        long loaded=SystemClock.elapsedRealtime()+60000L;
        boolean ready=false;while(screenActive()&&SystemClock.elapsedRealtime()<loaded){AtomicBoolean value=new AtomicBoolean();main(()->value.set(field(cls,"ready").getBoolean(pane)));if(value.get()){ready=true;break;}Thread.sleep(100);}
        check(ready,"actual packed WebView not ready");
        main(()->{
            android.widget.Button button=(android.widget.Button)field(cls,"dualRefresh").get(pane);
            check(field(cls,"ready").getBoolean(pane)&&!button.isEnabled()&&"".equals(field(cls,"riskDraft").get(pane)),"loaded empty profile guard");
            method(cls,"setRiskDraft",String.class).invoke(pane,LAB_PROFILE);
            generation=field(cls,"generation").getInt(pane);profileRevision=field(cls,"job").getInt(pane);
            check(generation>0&&profileRevision>=0&&LAB_PROFILE.equals(field(cls,"riskDraft").get(pane)),"exact original explicit pane profile");
        });
        Class<?> hook=Class.forName(cls.getName()+"$ButtonResearch",true,ctx.getClassLoader());
        Object callback=Proxy.newProxyInstance(ctx.getClassLoader(),new Class[]{hook},(proxy,m,args)->{
            if("run".equals(m.getName())){
                generation=(Integer)args[0];profileRevision=(Integer)args[1];nativeActive=(BooleanSupplier)args[3];
                check(LAB_PROFILE.equals(args[2])&&nativeActive.getAsBoolean()&&
                    ((AtomicBoolean)field(cls,"OWNER").get(null)).get()&&field(cls,"job").getInt(pane)==profileRevision,
                    "native original poll exact owner/profile/job");
                claimed=true;
                buttonProof(new JSONObject().put("segment",which).put("event","original_poll_claimed")
                    .put("generation",generation).put("revision",profileRevision).put("point",point()).put("owner",true)
                    .put("empty_profile_disabled",true).put("selected_profile",true).put("native_active",true)
                    .put("ready",false).put("publish",false));
                runClaimedSegment(ctx,which);return true;
            }
            if("finished".equals(m.getName())){buttonDone.complete(Boolean.TRUE.equals(args[0]));return null;}
            throw new UnsupportedOperationException("unexpected button hook");
        });
        main(()->{
            field(cls,"buttonResearch").set(pane,callback);
            android.widget.Button button=(android.widget.Button)field(cls,"dualRefresh").get(pane);
            check(button.isEnabled()&&button.performClick(),"actual normal dual button click refused");
        });
        check(Boolean.TRUE.equals(buttonDone.get(20,TimeUnit.MINUTES)),"actual original poll cleanup failed");
        recordReleased(ctx);
        check(nativeActive!=null&&!nativeActive.getAsBoolean(),"old original poll active guard not revoked");
        buttonProof(new JSONObject().put("segment",which).put("event","original_poll_released")
            .put("point",point()).put("owner",false).put("all_cleanup",true).put("native_active",false).put("ready",false).put("publish",false));
    }
    void runClaimedSegment(Context ctx,int which)throws Exception{
        channelType=Class.forName("expo.modules.btclocalanalysis.NtsProductWorkerChannelResearch",true,ctx.getClassLoader());
        privateChannel=channelType.getMethod("open",Context.class,BooleanSupplier.class,long.class)
            .invoke(null,a,(BooleanSupplier)this::owner,SystemClock.elapsedRealtime()+10000L);
        check(privateChannel!=null&&privateChannel!=oldPrivateChannel,"fresh actual private channel");
        check(call("warm","",SystemClock.elapsedRealtime()+90000L).getJSONObject("result").optBoolean("warm"),"actual private product worker warm");
        check(call("configure_explicit",LAB_PROFILE,SystemClock.elapsedRealtime()+10000L).getJSONObject("result").optBoolean("profile_accepted"),"actual explicit native pane profile accepted");
        preflight(ctx);
        if(which==1)originalNetwork=network(ctx);check(sameNetwork(ctx),"same validated physical network");
        long now=SystemClock.elapsedRealtime();
        check(((Long)method(cls,"rateWait",long.class).invoke(null,now))==0L,"existing rate cooldown");
        check(((Long)method(cls,"rollingWait",long.class).invoke(null,now))==0L,"existing rolling cooldown");
        check(((List<?>)method(cls,"volumeSnapshot").invoke(null)).isEmpty(),"existing volume isolation");
        check((Boolean)method(cls,"volumeReady",long.class).invoke(null,System.currentTimeMillis()),"existing volume fence");
        check(claimed&&nativeActive!=null&&nativeActive.getAsBoolean()&&((AtomicBoolean)field(cls,"OWNER").get(null)).get(),"original native poll owner still active");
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
            if(privateChannel!=null)try{revokePrivate();}catch(Exception ignored){}
            if(provider!=null)try{Thread t=(Thread)field(pc,"worker").get(provider);method(pc,"close").invoke(provider);if(t!=null)t.join(30000L);}catch(Exception ignored){}
            // On failed cleanup, do not release the owner for another attempt. The disposable process exits.
        }
    }
}
