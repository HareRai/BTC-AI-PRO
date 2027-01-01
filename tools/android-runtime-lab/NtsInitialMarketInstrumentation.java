package org.btcaipro.ntsinitiallab;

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
public final class NtsInitialMarketInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.ntsinitiallab";
    private Activity a;private Object pane,provider;private Class<?> cls,pc;
    private int generation;private boolean claimed;private final AtomicBoolean alive=new AtomicBoolean(true);
    private String prefix,full;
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
        try(InputStream in=getContext().getAssets().open("nts-observation.js");ByteArrayOutputStream out=new ByteArrayOutputStream()){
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
    String observe(String envelope,long until)throws Exception{
        JSONObject decoded=new JSONObject(envelope);String phase=decoded.getString("phase");
        if("prefix".equals(phase))prefix=envelope;else if("full".equals(phase))full=envelope;else return null;
        String encoded=Base64.encodeToString(envelope.getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP);
        final int count=(encoded.length()+32767)/32768;
        if(count<1||count>512)return null;
        main(()->{
            if(!owner()||SystemClock.elapsedRealtime()>=until)return;
            WebView web=(WebView)field(cls,"web").get(pane);
            web.evaluateJavascript("window.startNtsObservation(1,"+JSONObject.quote(phase)+")",null);
            for(int n=0;n<count;n++){
                if(!owner()||SystemClock.elapsedRealtime()>=until)return;
                String chunk=encoded.substring(n*32768,Math.min(encoded.length(),(n+1)*32768));
                web.evaluateJavascript("window.pushNtsObservation(1,"+n+","+count+","+JSONObject.quote(chunk)+")",null);
            }
            web.evaluateJavascript("window.finishNtsObservation(1)",null);
        });
        while(owner()&&SystemClock.elapsedRealtime()<until){
            String raw=js("window.ntsObservationReceipt(1,"+JSONObject.quote(phase)+")",until);
            if(raw!=null&&raw.length()<=8192){
                Object v=new JSONTokener(raw).nextValue();
                if(v instanceof String&&((String)v).length()<=4096){emit("NTS_MARKET_WEBVIEW "+v);return (String)v;}
            }Thread.sleep(50L);
        }
        return null;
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
            check("true".equals(js(source()+"\ntrue",SystemClock.elapsedRealtime()+5000L)),"actual packed observer hook");
            check("true".equals(js("window.beginNtsObservation(1)",SystemClock.elapsedRealtime()+1000L)),"actual observer owner");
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
            check((Boolean)method(pc,"start").invoke(provider),"native authenticated stream start");
            long warm=SystemClock.elapsedRealtime()+60000L;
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
            Object bridge=Proxy.newProxyInstance(ctx.getClassLoader(),new Class[]{gate},(proxy,m,args)->{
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
            check(pass&&reads==19&&prefix!=null&&full!=null,"initial market conditional proof refused");
            String rendered=js("typeof strategy==='undefined'?'':strategy.textContent",SystemClock.elapsedRealtime()+1000L);
            check(rendered!=null&&new JSONTokener(rendered).nextValue() instanceof String&&!rendered.contains("本分钟独立实时分析快照"),"no live strategy rendering");
            result.putString("stream","\nNTS_ANDROID_INITIAL_MARKET_PASS reads=19 ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            try{save(ctx,"nts-prefix.json",prefix);save(ctx,"nts-full.json",full);}catch(Exception ignored){}
            if(provider!=null)try{emit("NTS_MARKET_REFERENCE "+method(pc,"reason").invoke(provider)+" "+method(pc,"denialEvidence").invoke(provider));}catch(Exception ignored){}
            e.printStackTrace();result.putString("stream","\nNTS_ANDROID_INITIAL_MARKET_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);
        }finally{
            alive.set(false);
            if(provider!=null)try{method(pc,"close").invoke(provider);}catch(Exception ignored){}
            if(claimed)try{method(cls,"markRollingEnd",long.class).invoke(null,SystemClock.elapsedRealtime());((AtomicBoolean)field(cls,"OWNER").get(null)).set(false);}catch(Exception ignored){}
        }
    }
}
