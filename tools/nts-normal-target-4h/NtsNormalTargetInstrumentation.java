package org.btcaipro.ntsrollinglab;
import android.app.*;
import android.content.*;
import android.os.*;
import android.net.*;
import android.view.View;
import android.widget.Button;
import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** Test observes actual original pane/lease only; no injected runtime callbacks,
 * source replacement, fake market, reflection hooks, or synthetic readiness. */
public final class NtsNormalTargetInstrumentation extends Instrumentation {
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
    private static Network network(Context c){ConnectivityManager m=(ConnectivityManager)c.getSystemService(Context.CONNECTIVITY_SERVICE);return m==null?null:m.getActiveNetwork();}
    private static boolean validated(Context c){
        ConnectivityManager m=(ConnectivityManager)c.getSystemService(Context.CONNECTIVITY_SERVICE);
        Network n=m==null?null:m.getActiveNetwork();NetworkCapabilities caps=n==null?null:m.getNetworkCapabilities(n);
        return caps!=null&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }
    private JSONObject point()throws Exception{return new JSONObject().put("point",new JSONObject().put("wall",System.currentTimeMillis()).put("elapsed",SystemClock.elapsedRealtime()));}
    private void emitEvent(JSONObject v)throws Exception{emit(v.put("ready",false).put("publish",false).toString());}
    private static boolean clean(Class<?> lc,Object lease)throws Exception{return field(lc,"sourceJoined").getBoolean(lease)&&field(lc,"socketJoined").getBoolean(lease)&&
        field(lc,"workerJoined").getBoolean(lease)&&field(lc,"displayCleared").getBoolean(lease);}
    private long awaitCurrent(Object lease,Class<?> lc,AtomicBoolean owner,long span)throws Exception{
        long until=SystemClock.elapsedRealtime()+span+850000L;
        while(SystemClock.elapsedRealtime()<until){
            need(owner.get()&&field(cls,"foregroundLease").get(pane)==lease,"normal typed owner ended before actual duration");
            long first=field(lc,"firstCurrentElapsed").getLong(lease);
            int count=field(lc,"completedCount").getInt(lease),reads=field(lc,"initialReads").getInt(lease);
            long last=field(lc,"lastCertifiedCurrentElapsed").getLong(lease);
            if(first>=0&&last>=first&&reads==19&&count>=4&&last-first>=span)return first;
            Thread.sleep(100L);
        }
        throw new IllegalStateException("actual normal duration incomplete");
    }
    private long acquisitionElapsed(Object lease,Class<?> lc)throws Exception{return field(lc,"marketAcquisitionElapsed").getLong(lease);}
    private long claimElapsed(Object lease,Class<?> lc)throws Exception{return field(lc,"claimElapsed").getLong(lease);}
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
            final long target=1798891200000L;
            long untilTarget=SystemClock.elapsedRealtime()+900000L;
            Network initial=network(context);need(initial!=null&&validated(context),"actual default network");
            long first=-1L;boolean marked=false;
            while(SystemClock.elapsedRealtime()<untilTarget){
                need(owner.get()&&field(cls,"foregroundLease").get(pane)==lease&&validated(context)&&initial.equals(network(context)),"actual original owner/network ended before target");
                long now=SystemClock.elapsedRealtime(),wall=System.currentTimeMillis();
                first=field(lc,"firstCurrentElapsed").getLong(lease);
                long last=field(lc,"lastCertifiedCurrentElapsed").getLong(lease);
                int reads=field(lc,"initialReads").getInt(lease),count=field(lc,"completedCount").getInt(lease);
                if(!marked&&first>=0&&reads==19){
                    need(wall-(now-first)<target-60000L,"first certified current too late for declared target");
                    emitEvent(point().put("event","initial_current").put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                        .put("firstCurrentElapsed",first).put("claimElapsed",claimElapsed(lease,lc)).put("acquisitionElapsed",acquisitionElapsed(lease,lc))
                        .put("initialReads",reads).put("defaultValidated",true));marked=true;
                }
                if(marked&&last>=first&&wall>=target+185000L&&wall-(now-last)>=target+180000L&&count>=6){
                    emitEvent(point().put("event","target_duration").put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                        .put("firstCurrentElapsed",first).put("lastCertifiedCurrentElapsed",last).put("completed",count)
                        .put("claimElapsed",claimElapsed(lease,lc)).put("acquisitionElapsed",acquisitionElapsed(lease,lc))
                        .put("initialReads",reads).put("target",target).put("defaultValidated",true));break;
                }
                Thread.sleep(100L);
            }
            need(marked&&System.currentTimeMillis()>=target+185000L&&
                System.currentTimeMillis()-(SystemClock.elapsedRealtime()-field(lc,"lastCertifiedCurrentElapsed").getLong(lease))>=target+180000L&&
                field(lc,"completedCount").getInt(lease)>=6,"actual target observation incomplete");
            main(()->{Button b=(Button)field(cls,"dualRefresh").get(pane);need(b.isEnabled()&&b.performClick(),"actual stop dual");});
            until=SystemClock.elapsedRealtime()+45000L;
            while(owner.get()&&SystemClock.elapsedRealtime()<until)Thread.sleep(100L);
            need(!owner.get()&&field(cls,"foregroundLease").get(pane)==null&&clean(lc,lease)&&field(lc,"rollingCleanup").getBoolean(lease),"actual final cleanup barrier");
            need(field(cls,"pendingRollingRecovery").get(pane)==null&&field(cls,"pendingSourceRecovery").get(pane)==null,"stop never arms retry");
            emitEvent(point().put("event","final_cleanup").put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                .put("ownerReleased",true).put("nativeActive",false).put("noRetry",true));
            emit("NORMAL_TARGET4H_PASS ready=false publish=false");
            result.putString("stream","\nNORMAL_TARGET4H_PASS ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nNORMAL_TARGET4H_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
