package org.btcaipro.productportresearch;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import java.lang.reflect.InvocationTargetException;
/** Actual Android synthetic positive transport only. No market/source proof. */
public final class NtsProductPortInstrumentation extends Instrumentation {
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
    @Override public void onStart(){Bundle r=new Bundle();boolean ok=false;try{
        Context ctx=getTargetContext();if(!"com.btcaipro.app.productpairpositive".equals(ctx.getPackageName()))throw new IllegalStateException("isolated synthetic fixture package only");
        Intent i=ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);Activity a=startActivitySync(i);
        Class<?> c=Class.forName("expo.modules.btclocalanalysis.NtsPackedPairPositiveControls",true,ctx.getClassLoader());
        ok=Boolean.TRUE.equals(c.getMethod("run",Activity.class).invoke(null,a));
        if(!ok)throw new IllegalStateException("synthetic private pair rejected");
        r.putString("stream","\nSYNTHETIC_PACKED_PAIR_PASS actual_worker=true native_only=true two_original_rollbacks=true one_use=true empty_sql=true teardown=true publish=false\n");
    }catch(Throwable x){Throwable t=x instanceof InvocationTargetException&&x.getCause()!=null?x.getCause():x;r.putString("stream","\nSYNTHETIC_PACKED_PAIR_REFUSED "+t.getClass().getSimpleName()+": "+t.getMessage()+"\n");ok=false;}
    finish(ok?Activity.RESULT_OK:Activity.RESULT_CANCELED,r);}
}
