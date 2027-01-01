package org.btcaipro.productbootresearch;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.webkit.WebView;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;
import org.json.JSONTokener;

/** Offline disposable actual original ClosedAnalysisPane WebView boot
 * research. No NTS, market socket/REST, profile of a user, real journal or
 * publication. Explicit test-only profile is supplied once per test worker. */
public final class NtsProductBootInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.productbootresearch";
    private static final String LAB_PROFILE="{\"capital\":\"20000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private Activity activity;private Object pane;private Class<?> klass;private int generation;private boolean alive=true;
    interface Work{void run()throws Exception;}
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
    private void main(Work w)throws Exception{
        AtomicReference<Throwable> error=new AtomicReference<>();
        runOnMainSync(()->{try{w.run();}catch(Throwable t){error.set(t);}});
        if(error.get()!=null)throw new Exception(error.get());
    }
    static Field field(Class<?> c,String key)throws Exception{Field f=c.getDeclaredField(key);f.setAccessible(true);return f;}
    static void need(boolean x,String detail){if(!x)throw new IllegalStateException(detail);}
    boolean owner(){
        try{return alive&&activity!=null&&!activity.isFinishing()&&pane!=null&&((View)pane).isAttachedToWindow()&&
                ((View)pane).getWindowVisibility()==View.VISIBLE&&field(klass,"generation").getInt(pane)==generation&&
                "".equals(field(klass,"riskDraft").get(pane));}catch(Exception e){return false;}
    }
    String js(String s,long deadline)throws Exception{
        CompletableFuture<String> r=new CompletableFuture<>();
        main(()->{
            if(!owner()||SystemClock.elapsedRealtime()>=deadline){r.complete(null);return;}
            ((WebView)field(klass,"web").get(pane)).evaluateJavascript(s,r::complete);
        });
        try{return r.get(Math.max(1,Math.min(10000L,deadline-SystemClock.elapsedRealtime())),TimeUnit.MILLISECONDS);}
        catch(TimeoutException e){return null;}
    }
    String page()throws Exception{
        try(InputStream in=getContext().getAssets().open("product-boot-page.js");ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){need(out.size()+n<=65536,"test page cap");out.write(b,0,n);}
            return out.toString("UTF-8");
        }
    }
    JSONObject call(int id,String mode,String raw,long revision,long ownerGeneration,long budget)throws Exception{
        long start=SystemClock.elapsedRealtime(),until=start+budget;
        String command="window.productBootCall("+id+","+JSONObject.quote(mode)+","+JSONObject.quote(raw)+","+revision+","+ownerGeneration+")";
        need("true".equals(js(command,until)),"test private call");
        while(owner()&&SystemClock.elapsedRealtime()<until){
            String v=js("window.productBootReceipt("+id+")",until);
            if(v!=null&&!"null".equals(v)){
                Object decoded=new JSONTokener(v).nextValue();need(decoded instanceof JSONObject,"bounded typed receipt");
                JSONObject o=(JSONObject)decoded;
                need(Boolean.FALSE.equals(o.opt("ready"))&&Boolean.FALSE.equals(o.opt("publish")),"forbidden ready/publish");
                need(o.toString().length()<8192,"bounded receipt");
                return o;
            }
            Thread.sleep(10L);
        }
        throw new IllegalStateException("bounded worker receipt deadline");
    }
    void warm()throws Exception{
        need("true".equals(js("window.productBootNew()",SystemClock.elapsedRealtime()+10000L)),"new isolated worker");
        need(Boolean.TRUE.equals(call(1,"warm","",0,0,90000L).opt("warm")),"actual WebView/Pyodide warm");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();Context ctx=getTargetContext();
        try{
            need(PKG.equals(ctx.getPackageName()),"disposable package");
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);need(i!=null,"launch");i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity=startActivitySync(i);waitForIdleSync();
            klass=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,ctx.getClassLoader());
            main(()->{pane=klass.getConstructor(Context.class).newInstance(activity);activity.setContentView((View)pane);generation=field(klass,"generation").getInt(pane);});
            long until=SystemClock.elapsedRealtime()+60000L;boolean ready=false;
            while(owner()&&SystemClock.elapsedRealtime()<until){
                AtomicReference<Boolean> b=new AtomicReference<>(false);
                main(()->b.set(field(klass,"ready").getBoolean(pane)));if(b.get()){ready=true;break;}Thread.sleep(50L);
            }
            need(ready,"original pane loaded");
            js(page(),SystemClock.elapsedRealtime()+10000L);
            warm();JSONObject a=call(2,"initial","{}",0,0,10000L);
            need(Boolean.TRUE.equals(a.opt("refused")),"no default profile");
            warm();JSONObject b=call(2,"configure_explicit",LAB_PROFILE,7,3,10000L);
            need(Boolean.TRUE.equals(b.opt("profile_accepted"))&&b.length()==3,"bounded explicit synthetic profile acknowledgement");
            JSONObject c=call(3,"take_frozen","{\"serial\":1,\"session\":1,\"revision\":7,\"owner_generation\":3}",0,0,10000L);
            need(Boolean.TRUE.equals(c.opt("refused")),"premature view");
            warm();need(Boolean.TRUE.equals(call(2,"configure_explicit",LAB_PROFILE,8,4,10000L).opt("profile_accepted")),"new explicit test owner");
            need(Boolean.TRUE.equals(call(3,"configure_explicit",LAB_PROFILE,8,4,10000L).opt("refused")),"duplicate risk revision");
            result.putString("stream","\nPRODUCT_PROFILELESS_WEBVIEW_BOOT_PASS workers=3 no_default=true explicit=true premature_view_refused=true duplicate_profile_refused=true ready=false publish=false\n");
        }catch(Throwable e){result.putString("stream","\nPRODUCT_PROFILELESS_WEBVIEW_BOOT_REFUSED "+e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage())+"\n");}
        finally{
            try{if(owner())js("window.productBootClose()",SystemClock.elapsedRealtime()+1000L);}catch(Exception ignored){}
            alive=false;try{if(activity!=null)main(()->activity.finish());}catch(Exception ignored){}
        }
        finish(result.getString("stream","").contains("BOOT_PASS")?Activity.RESULT_OK:Activity.RESULT_CANCELED,result);
    }
}
