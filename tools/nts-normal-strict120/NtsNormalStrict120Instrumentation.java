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
public final class NtsNormalStrict120Instrumentation extends Instrumentation {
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
            if(first>=0&&reads==19&&count>=4&&SystemClock.elapsedRealtime()-first>=span)return first;
            Thread.sleep(100L);
        }
        throw new IllegalStateException("actual normal duration incomplete");
    }
    private long acquisitionElapsed()throws Exception{
        java.lang.reflect.Method m=cls.getDeclaredMethod("lastAcquisitionStart");m.setAccessible(true);
        return ((Long)m.invoke(null)).longValue(); // read-only original acquisition stamp
    }
    private long awaitStudyEnd(Object lease,Class<?> lc,AtomicBoolean owner,long target)throws Exception{
        while(SystemClock.elapsedRealtime()<=target+3000L){
            need(owner.get()&&field(cls,"foregroundLease").get(pane)==lease,"fresh owner ended before strict duration");
            long first=field(lc,"firstCurrentElapsed").getLong(lease);
            int count=field(lc,"completedCount").getInt(lease),reads=field(lc,"initialReads").getInt(lease);
            if(first>=0&&reads==19&&count>=4&&SystemClock.elapsedRealtime()-first>=240000L&&SystemClock.elapsedRealtime()>=target)return first;
            Thread.sleep(100L);
        }
        throw new IllegalStateException("strict actual study endpoint unavailable");
    }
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
            long first=awaitCurrent(lease,lc,owner,3605000L);
            long target=first+7205000L;
            int firstCount=field(lc,"completedCount").getInt(lease);
            long initialJob=ownerJob,initialGeneration=ownerGeneration;
            JSONObject cut=point().put("event","cut_request").put("ownerJob",initialJob).put("ownerGeneration",initialGeneration)
                .put("firstCurrentElapsed",first).put("acquisitionElapsed",acquisitionElapsed()).put("studyTargetElapsed",target).put("completed",firstCount).put("initialReads",19).put("defaultValidated",validated(context));
            need(cut.getBoolean("defaultValidated"),"actual validated default before cut");emitEvent(cut);
            emit("NTS_NORMAL_120M_CUT_READY"); // The host disables actual disposable network interfaces.
            long cutElapsed=cut.getJSONObject("point").getLong("elapsed");
            until=SystemClock.elapsedRealtime()+25000L;
            boolean lost=false;
            while(SystemClock.elapsedRealtime()<until){
                if(!validated(context)){emitEvent(point().put("event","actual_network_lost").put("defaultValidated",false));lost=true;break;}
                Thread.sleep(50L);
            }
            need(lost,"actual Android validated default loss not witnessed");
            until=SystemClock.elapsedRealtime()+90000L;
            Object plan=null;
            while(SystemClock.elapsedRealtime()<until){
                final Object[] seen={null};
                main(()->{if(!owner.get()&&field(cls,"foregroundLease").get(pane)==null)seen[0]=field(cls,"pendingRollingRecovery").get(pane);});
                if(seen[0]!=null){plan=seen[0];break;}
                need(field(cls,"pendingSourceRecovery").get(pane)==null,"not actual wire recovery");
                Thread.sleep(50L);
            }
            need(plan!=null&&clean(lc,lease),"old owner cleanup and original reconnect plan missing");
            Object priorSource=field(lc,"source").get(lease),priorSocket=field(lc,"socket").get(lease);
            need(priorSource!=null&&priorSocket!=null,"actual retired source and socket identity");
            java.lang.reflect.Method sourceCurrent=priorSource.getClass().getDeclaredMethod("current");sourceCurrent.setAccessible(true);
            java.lang.reflect.Method socketSession=priorSocket.getClass().getDeclaredMethod("currentSession");socketSession.setAccessible(true);
            need(sourceCurrent.invoke(priorSource)==null&&((Long)socketSession.invoke(priorSocket)).longValue()==0L,"old current source/socket not revoked");
            long notBefore=field(plan.getClass(),"notBefore").getLong(plan);
            int attempt=field(plan.getClass(),"attempt").getInt(plan);
            need(attempt==1&&notBefore>=cutElapsed+300000L,"original minimum wire quiet");
            need(!owner.get()&&field(cls,"foregroundLease").get(pane)==null,"old original owner release");
            emitEvent(point().put("event","wire_plan_seen").put("ownerJob",initialJob).put("ownerGeneration",initialGeneration)
                .put("notBefore",notBefore).put("attempt",attempt).put("oldCleanup",true).put("oldOwnerReleased",true).put("sourceRevoked",true).put("socketRevoked",true));
            // Observe original user-visible recovery plan, never invoke poll or plan.take.
            boolean restored=false;
            Object fresh=null;
            until=notBefore+15000L;
            while(SystemClock.elapsedRealtime()<until){
                if(!restored&&validated(context)){restored=true;emitEvent(point().put("event","actual_network_restored").put("defaultValidated",true));}
                final Object[] state={null,null};final boolean[] claimed={false};final long[] observed={0L};
                main(()->{state[0]=field(cls,"foregroundLease").get(pane);state[1]=field(cls,"pendingRollingRecovery").get(pane);claimed[0]=owner.get();observed[0]=SystemClock.elapsedRealtime();});
                long now=observed[0];
                need(field(cls,"pendingSourceRecovery").get(pane)==null,"unexpected source-recovery plan");
                if(now<notBefore)need(!claimed[0]&&state[0]==null&&state[1]==plan,"original quiet violated");
                if(state[0]!=null){
                    need(now>=notBefore&&state[0]!=lease&&claimed[0]&&state[1]==null,"new normal owner acquired prematurely");
                    fresh=state[0];break;
                }
                Thread.sleep(100L);
            }
            need(restored&&fresh!=null,"original automatic wire recovery did not claim fresh owner");
            Class<?> fc=fresh.getClass();
            long secondJob=field(fc,"job").getInt(fresh),secondGeneration=field(fc,"generation").getInt(fresh);
            need(secondJob>initialJob&&secondGeneration==initialGeneration,"new original lease identity");
            emitEvent(point().put("event","fresh_owner_claimed").put("ownerJob",secondJob).put("ownerGeneration",secondGeneration)
                .put("notBefore",notBefore).put("owner",true).put("defaultValidated",validated(context)));
            long secondFirst=awaitStudyEnd(fresh,fc,owner,target);int secondCount=field(fc,"completedCount").getInt(fresh);
            need(secondFirst>=notBefore&&validated(context),"fresh actual current network");
            for(String f:new String[]{"source","worker","socket"})need(field(fc,f).get(fresh)!=null&&field(fc,f).get(fresh)!=field(lc,f).get(lease),"new actual "+f+" identity");
            emitEvent(point().put("event","fresh_duration").put("ownerJob",secondJob).put("ownerGeneration",secondGeneration)
                .put("firstCurrentElapsed",secondFirst).put("acquisitionElapsed",acquisitionElapsed()).put("studyTargetElapsed",target).put("completed",secondCount).put("initialReads",19).put("defaultValidated",true));
            main(()->{Button b=(Button)field(cls,"dualRefresh").get(pane);need(b.isEnabled()&&b.performClick(),"actual stop dual");});
            until=SystemClock.elapsedRealtime()+45000L;
            while(owner.get()&&SystemClock.elapsedRealtime()<until)Thread.sleep(100L);
            need(!owner.get()&&field(cls,"foregroundLease").get(pane)==null&&clean(fc,fresh),"actual fresh owner cleanup barrier");
            need(field(cls,"pendingRollingRecovery").get(pane)==null&&field(cls,"pendingSourceRecovery").get(pane)==null,"stop never arms retry");
            emitEvent(point().put("event","final_cleanup").put("ownerJob",secondJob).put("ownerGeneration",secondGeneration)
                .put("ownerReleased",true).put("nativeActive",false).put("noRetry",true));
            emit("NORMAL_FOREGROUND_120M_PASS ready=false publish=false");
            result.putString("stream","\nNORMAL_FOREGROUND_120M_PASS ready=false publish=false\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nNORMAL_FOREGROUND_120M_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
