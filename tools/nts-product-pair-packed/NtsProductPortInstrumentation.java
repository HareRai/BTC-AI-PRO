package org.btcaipro.productportresearch;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import java.lang.reflect.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import org.json.JSONObject;

/** Actual packed worker and actual native MessagePort, completely offline.
 * Synthetic explicitly selected profile only; no market, NTS, real journal,
 * private pair output, user credentials or publication. */
public final class NtsProductPortInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.productportresearch";
    private static final String LAB_PROFILE="{\"capital\":\"20000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private Activity activity;private Class<?> type;
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
    static void need(boolean ok,String m){if(!ok)throw new IllegalStateException(m);}
    long deadline(long budget){return SystemClock.elapsedRealtime()+budget;}
    Object open(AtomicBoolean owner)throws Exception{
        return type.getMethod("open",Context.class,BooleanSupplier.class,long.class).invoke(null,activity,(BooleanSupplier)owner::get,deadline(10000L));
    }
    JSONObject call(Object c,String mode,String raw,int rev,int gen,long budget)throws Exception{
        JSONObject envelope=(JSONObject)type.getMethod("call",String.class,String.class,int.class,int.class,long.class)
            .invoke(c,mode,raw,rev,gen,deadline(budget));
        need(envelope.length()==5&&envelope.getLong("after_us")>=envelope.getLong("before_us")&&
            envelope.getLong("wall_after")>=envelope.getLong("wall_before"),"native dispatch time receipt");
        JSONObject r=envelope.getJSONObject("result");
        need(Boolean.FALSE.equals(r.opt("ready"))&&Boolean.FALSE.equals(r.opt("publish")),"forbidden readiness");
        return r;
    }
    void warm(Object c)throws Exception{need(Boolean.TRUE.equals(call(c,"warm","",0,0,90000L).opt("warm")),"actual worker warm");}
    void teardown(Object c)throws Exception{need(Boolean.TRUE.equals(type.getMethod("closeAndAwait",long.class).invoke(c,deadline(5000L))),"actual native port teardown");}
    @Override public void onStart(){
        Bundle r=new Bundle();Object c=null;boolean success=false;
        try{
            Context ctx=getTargetContext();need(PKG.equals(ctx.getPackageName()),"disposable package");
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);need(i!=null,"launch");i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity=startActivitySync(i);
            type=Class.forName("expo.modules.btclocalanalysis.NtsProductWorkerChannelResearch",true,ctx.getClassLoader());
            AtomicBoolean owner=new AtomicBoolean(true);
            c=open(owner);warm(c);need(Boolean.TRUE.equals(call(c,"initial","{}",0,0,10000L).opt("refused")),"no default profile");teardown(c);c=null;
            c=open(owner);warm(c);
            JSONObject b=call(c,"configure_explicit",LAB_PROFILE,7,3,10000L);
            need(Boolean.TRUE.equals(b.opt("profile_accepted"))&&b.length()==3,"actual explicit synthetic profile");
            JSONObject probe=call(c,"probe","",0,0,10000L);need(probe.has("context")&&probe.has("performance_us")&&probe.has("wall"),"actual native-to-Worker probe");
            need(Boolean.TRUE.equals(call(c,"take_frozen","{\"serial\":1,\"session\":1,\"revision\":7,\"owner_generation\":3}",0,0,10000L).opt("refused")),"premature frozen refusal");
            teardown(c);c=null;
            c=open(owner);warm(c);
            need(Boolean.TRUE.equals(call(c,"configure_explicit",LAB_PROFILE,8,4,10000L).opt("profile_accepted")),"actual new owner");
            need(Boolean.TRUE.equals(call(c,"configure_explicit",LAB_PROFILE,8,4,10000L).opt("refused")),"duplicate profile refusal");
            teardown(c);c=null;
            c=open(owner);owner.set(false);boolean refused=false;
            try{call(c,"warm","",0,0,1000L);}catch(InvocationTargetException e){refused=true;}
            need(refused,"revoked native owner refused");teardown(c);c=null;
            Class<?> pair=Class.forName("expo.modules.btclocalanalysis.NtsPackedPairNegativeControls",true,ctx.getClassLoader());
            Object checked=pair.getMethod("run",Activity.class,String.class).invoke(null,activity,LAB_PROFILE);
            need(Boolean.TRUE.equals(checked),"actual packed native pair early refusal");
            r.putString("stream","\nPRODUCT_NATIVE_PORT_PASS workers=3 no_default=true explicit=true probe=true premature_refused=true duplicate_refused=true owner_revoked=true teardown=true private_pair_early_refused=true stale_guard_refused=true general_pair_refused=true empty_sql=true publish=false\n");
            success=true;
        }catch(Throwable e){
            Throwable t=e instanceof InvocationTargetException&&e.getCause()!=null?e.getCause():e;
            r.putString("stream","\nPRODUCT_NATIVE_PORT_REFUSED "+t.getClass().getSimpleName()+": "+t.getMessage()+"\n");
            success=false;
        }finally{if(c!=null)try{teardown(c);}catch(Exception ignored){} }
        finish(success?Activity.RESULT_OK:Activity.RESULT_CANCELED,r);
    }
}
