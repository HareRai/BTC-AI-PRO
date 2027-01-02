package org.btcaipro.ntsrollinglab;
import android.app.*;
import android.content.*;
import android.os.*;
import android.view.View;
import android.widget.Button;
import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** Test observes actual original pane/lease only; no injected runtime callbacks,
 * source replacement, fake market, reflection hooks, or synthetic readiness. */
public final class NtsNormalContinuationInstrumentation extends Instrumentation {
    private static final String LAB_PROFILE="{\"capital\":\"20000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private static final String PKG="com.btcaipro.app.previewhistory";
    private Activity activity;private Object pane;private Class<?> cls;
    private interface Ui {void run()throws Exception;}
    private void main(Ui f)throws Exception{
        final Exception[] error={null};
        runOnMainSync(()->{try{f.run();}catch(Exception e){error[0]=e;}});
        if(error[0]!=null)throw error[0];
    }
    private static Field field(Class<?> c,String n)throws Exception{Field f=c.getDeclaredField(n);f.setAccessible(true);return f;}
    private static void need(boolean b,String s){if(!b)throw new IllegalStateException(s);}
    private void emit(String s){Bundle b=new Bundle();b.putString("stream","\n"+s+"\n");sendStatus(0,b);}
    @Override public void onCreate(Bundle arguments){super.onCreate(arguments);start();}
    @Override public void onStart(){
        Bundle result=new Bundle();try{
            Context context=getTargetContext();need(PKG.equals(context.getPackageName()),"exact isolated preview package");
            Intent i=context.getPackageManager().getLaunchIntentForPackage(PKG);need(i!=null,"launcher");i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity=startActivitySync(i);waitForIdleSync();
            cls=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,context.getClassLoader());
            main(()->{pane=cls.getConstructor(Context.class).newInstance(activity);activity.setContentView((View)pane);});
            long until=SystemClock.elapsedRealtime()+60000L;boolean ready=false;
            while(SystemClock.elapsedRealtime()<until){
                AtomicBoolean b=new AtomicBoolean();main(()->b.set(field(cls,"ready").getBoolean(pane)));
                if(b.get()){ready=true;break;}Thread.sleep(100L);
            }
            need(ready,"actual original pane not ready");
            main(()->{
                Button b=(Button)field(cls,"dualRefresh").get(pane);
                need(!b.isEnabled()&&"".equals(field(cls,"riskDraft").get(pane)),"empty profile guard");
                cls.getMethod("setRiskDraft",String.class).invoke(pane,LAB_PROFILE);
                need(b.isEnabled()&&b.performClick(),"actual original dual button click");
            });
            Object lease=field(cls,"foregroundLease").get(pane);need(lease!=null,"normal typed lease created");
            Class<?> lc=lease.getClass();long ownerJob=field(lc,"job").getInt(lease),ownerGeneration=field(lc,"generation").getInt(lease);AtomicBoolean owner=(AtomicBoolean)field(cls,"OWNER").get(null);
            until=SystemClock.elapsedRealtime()+1300000L;long first=-1L;int completed=0;int reads=0;
            while(SystemClock.elapsedRealtime()<until){
                need(owner.get()&&field(cls,"foregroundLease").get(pane)==lease,"normal typed owner ended before continuity observation");
                first=field(lc,"firstCurrentElapsed").getLong(lease);completed=field(lc,"completedCount").getInt(lease);
                reads=field(lc,"initialReads").getInt(lease);
                if(first>=0L&&reads==19&&completed>=12&&field(lc,"lastCertifiedCurrentElapsed").getLong(lease)-first>=725000L)break;
                Thread.sleep(100L);
            }
            need(first>=0&&reads==19&&completed>=12&&field(lc,"lastCertifiedCurrentElapsed").getLong(lease)-first>=725000L,"actual certified normal 12-minute foreground result");
            emit(new JSONObject().put("actual_normal_typed_lease",true).put("initial_reads",reads).put("completed_minutes",completed)
                .put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration).put("firstCurrentElapsed",first).put("current_duration_ms",field(lc,"lastCertifiedCurrentElapsed").getLong(lease)-first).put("ready",false).put("publish",false).toString());
            main(()->{Button b=(Button)field(cls,"dualRefresh").get(pane);need(b.isEnabled()&&b.performClick(),"actual stop dual");});
            until=SystemClock.elapsedRealtime()+45000L;
            while(owner.get()&&SystemClock.elapsedRealtime()<until)Thread.sleep(100L);
            need(!owner.get()&&field(cls,"foregroundLease").get(pane)==null&&field(lc,"sourceJoined").getBoolean(lease)&&
                field(lc,"socketJoined").getBoolean(lease)&&field(lc,"workerJoined").getBoolean(lease)&&
                field(lc,"displayCleared").getBoolean(lease),"actual owner cleanup barrier");
            need(field(cls,"pendingRollingRecovery").get(pane)==null&&field(cls,"pendingSourceRecovery").get(pane)==null,"stop never arms retry");
            emit(new JSONObject().put("actual_owner_cleanup",true).put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                .put("ownerReleased",!owner.get()).put("nativeActive",field(cls,"foregroundLease").get(pane)!=null)
                .put("noRetry",field(cls,"pendingRollingRecovery").get(pane)==null&&field(cls,"pendingSourceRecovery").get(pane)==null)
                .put("ready",false).put("publish",false).toString());
            emit("NORMAL_CONTINUATION12_PASS ready=false publish=false");
            result.putString("stream","\nNORMAL_CONTINUATION12_PASS ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nNORMAL_CONTINUATION12_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
