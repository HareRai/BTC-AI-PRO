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
public final class NtsNormalNaturalSourceInstrumentation extends Instrumentation {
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
            long first=awaitCurrent(lease,lc,owner,0L);
            Network initial=network(context);need(initial!=null&&validated(context),"actual default network");
            long acq=acquisitionElapsed(lease,lc);
            emitEvent(point().put("event","initial_current").put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                .put("firstCurrentElapsed",first).put("claimElapsed",claimElapsed(lease,lc)).put("acquisitionElapsed",acq).put("initialReads",19).put("defaultValidated",true));
            // Wait only for a NATURAL fixed-envelope escape. No interface cut, no
            // time/source modification, no forced retirement. One real source plan.
            Object plan=null;until=first+3600000L;
            while(SystemClock.elapsedRealtime()<until){
                need(validated(context)&&initial.equals(network(context)),"actual default network changed");
                final Object[] seen={null,null,null};final boolean[] claimed={false};
                main(()->{seen[0]=field(cls,"foregroundLease").get(pane);seen[1]=field(cls,"pendingSourceRecovery").get(pane);
                    seen[2]=field(cls,"pendingRollingRecovery").get(pane);claimed[0]=owner.get();});
                need(seen[2]==null,"unexpected wire plan");
                if(seen[1]!=null){need(seen[0]==null&&!claimed[0],"source plan before old owner release");plan=seen[1];break;}
                need(seen[0]==null||seen[0]==lease,"unexpected owner replacement");
                if(seen[0]==null&&!claimed[0]){
                    final boolean[] running={false};main(()->running[0]=field(cls,"rollingRunning").getBoolean(pane));
                    need(running[0],"normal typed owner terminated without natural recovery");
                }
                Thread.sleep(100L);
            }
            // Bounded observation ended without a witnessed natural plan.
            // Recheck on the actual UI thread: if the plan appeared in the
            // final interval, follow it normally; otherwise stop by the real
            // button and require the normal cleanup before reporting failure.
            if(plan==null){
                final Object[] late={null};final boolean[] stopped={false};
                main(()->{
                    Object wire=field(cls,"pendingRollingRecovery").get(pane);
                    need(wire==null,"unexpected wire plan at study cutoff");
                    late[0]=field(cls,"pendingSourceRecovery").get(pane);
                    Object seen=field(cls,"foregroundLease").get(pane);
                    if(late[0]!=null){need(seen==null&&!owner.get(),"late source plan before old owner release");return;}
                    need(seen==lease&&owner.get(),"owner missing at unwitnessed study cutoff");
                    Button b=(Button)field(cls,"dualRefresh").get(pane);
                    need(b.isEnabled()&&b.performClick(),"actual stop after unwitnessed study");stopped[0]=true;
                });
                if(late[0]!=null)plan=late[0];
                else{
                    need(stopped[0],"unwitnessed original stop not requested");
                    long stopUntil=SystemClock.elapsedRealtime()+45000L;
                    while(owner.get()&&SystemClock.elapsedRealtime()<stopUntil)Thread.sleep(100L);
                    need(!owner.get()&&field(cls,"foregroundLease").get(pane)==null&&clean(lc,lease)&&field(lc,"rollingCleanup").getBoolean(lease),"unwitnessed cleanup barrier");
                    need(field(cls,"pendingRollingRecovery").get(pane)==null&&field(cls,"pendingSourceRecovery").get(pane)==null,"unwitnessed stop never arms retry");
                    emitEvent(point().put("event","unwitnessed_clean_stop").put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                        .put("firstCurrentElapsed",first).put("completed",field(lc,"completedCount").getInt(lease))
                        .put("initialReads",19).put("ownerReleased",true).put("nativeActive",false).put("noRetry",true));
                    throw new IllegalStateException("no natural source escape observed in 60-minute witness window; clean stop, not passed");
                }
            }
            need(plan!=null&&clean(lc,lease)&&field(lc,"rollingCleanup").getBoolean(lease),"no witnessed natural recovery plan and old barrier within study");
            Object priorSource=field(lc,"source").get(lease),priorSocket=field(lc,"socket").get(lease),priorWorker=field(lc,"worker").get(lease);
            need(priorSource!=null&&priorSocket!=null&&priorWorker!=null,"old actual objects");
            java.lang.reflect.Method sourceCurrent=priorSource.getClass().getDeclaredMethod("current");sourceCurrent.setAccessible(true);
            java.lang.reflect.Method socketSession=priorSocket.getClass().getDeclaredMethod("currentSession");socketSession.setAccessible(true);
            need(sourceCurrent.invoke(priorSource)==null&&((Long)socketSession.invoke(priorSocket)).longValue()==0L,"old source/socket not revoked");
            long notBefore=field(plan.getClass(),"notBefore").getLong(plan);
            need(field(cls,"sourceRenewals").getInt(pane)==0&&notBefore>SystemClock.elapsedRealtime(),"one unused original source renewal");
            emitEvent(point().put("event","source_plan_seen").put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
                .put("notBefore",notBefore).put("oldCleanup",true).put("oldOwnerReleased",true).put("sourceRevoked",true).put("socketRevoked",true).put("defaultValidated",true));
            Object fresh=null;until=notBefore+15000L;
            while(SystemClock.elapsedRealtime()<until){
                need(validated(context)&&initial.equals(network(context)),"default changed during original quiet");
                final Object[] state={null,null,null};final boolean[] claimed={false};final long[] observed={0L};
                main(()->{state[0]=field(cls,"foregroundLease").get(pane);state[1]=field(cls,"pendingSourceRecovery").get(pane);state[2]=field(cls,"pendingRollingRecovery").get(pane);claimed[0]=owner.get();observed[0]=SystemClock.elapsedRealtime();});
                need(state[2]==null,"wire retry instead of source renewal");
                long now=observed[0];
                if(now<notBefore)need(!claimed[0]&&state[0]==null&&state[1]==plan,"original source quiet violated");
                if(state[0]!=null){
                    need(now>=notBefore&&state[0]!=lease&&claimed[0]&&state[1]==null,"fresh owner acquired prematurely");
                    fresh=state[0];break;
                }
                Thread.sleep(100L);
            }
            need(fresh!=null&&field(cls,"sourceRenewals").getInt(pane)==1,"original one-use natural renewal did not acquire");
            Class<?> fc=fresh.getClass();
            long secondJob=field(fc,"job").getInt(fresh),secondGeneration=field(fc,"generation").getInt(fresh);
            need(secondJob>ownerJob&&secondGeneration==ownerGeneration,"fresh typed identity");
            emitEvent(point().put("event","fresh_source_owner").put("ownerJob",secondJob).put("ownerGeneration",secondGeneration)
                .put("notBefore",notBefore).put("claimElapsed",claimElapsed(fresh,fc)).put("sourceRenewals",1).put("defaultValidated",true));
            long secondFirst=awaitCurrent(fresh,fc,owner,240000L);
            need(secondFirst>=notBefore&&validated(context)&&initial.equals(network(context)),"fresh actual same network");
            for(String f:new String[]{"source","worker","socket"})need(field(fc,f).get(fresh)!=null&&field(fc,f).get(fresh)!=field(lc,f).get(lease),"new actual "+f+" identity");
            emitEvent(point().put("event","fresh_duration").put("ownerJob",secondJob).put("ownerGeneration",secondGeneration)
                .put("firstCurrentElapsed",secondFirst).put("lastCertifiedCurrentElapsed",field(fc,"lastCertifiedCurrentElapsed").getLong(fresh))
                .put("claimElapsed",claimElapsed(fresh,fc)).put("acquisitionElapsed",acquisitionElapsed(fresh,fc))
                .put("completed",field(fc,"completedCount").getInt(fresh)).put("initialReads",19).put("defaultValidated",true));
            main(()->{Button b=(Button)field(cls,"dualRefresh").get(pane);need(b.isEnabled()&&b.performClick(),"actual stop dual");});
            until=SystemClock.elapsedRealtime()+45000L;
            while(owner.get()&&SystemClock.elapsedRealtime()<until)Thread.sleep(100L);
            need(!owner.get()&&field(cls,"foregroundLease").get(pane)==null&&clean(fc,fresh)&&field(fc,"rollingCleanup").getBoolean(fresh),"fresh cleanup barrier");
            need(field(cls,"pendingRollingRecovery").get(pane)==null&&field(cls,"pendingSourceRecovery").get(pane)==null,"stop never arms retry");
            emitEvent(point().put("event","final_cleanup").put("ownerJob",secondJob).put("ownerGeneration",secondGeneration)
                .put("ownerReleased",true).put("nativeActive",false).put("noRetry",true));
            emit("NORMAL_NATURAL_SOURCE_PASS ready=false publish=false");
            result.putString("stream","\nNORMAL_NATURAL_SOURCE_PASS ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nNORMAL_NATURAL_SOURCE_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
