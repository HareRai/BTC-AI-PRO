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
public final class NtsNormalStrictMultiInstrumentation extends Instrumentation {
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
    private static final long CUT_TARGET=3605000L,CUT_LATEST=3660000L,END_TARGET=7205000L,END_LATEST=7210000L;
    private static class Observation {
        Object lease,sourcePlan,wirePlan;boolean owner,running;long at;
        int sourceRenewals,wireRetries;
    }
    private Observation observe(AtomicBoolean owner)throws Exception{
        Observation o=new Observation();main(()->{o.lease=field(cls,"foregroundLease").get(pane);o.sourcePlan=field(cls,"pendingSourceRecovery").get(pane);o.wirePlan=field(cls,"pendingRollingRecovery").get(pane);
            o.owner=owner.get();o.running=field(cls,"rollingRunning").getBoolean(pane);o.sourceRenewals=field(cls,"sourceRenewals").getInt(pane);o.wireRetries=field(cls,"rollingRetries").getInt(pane);o.at=SystemClock.elapsedRealtime();});return o;
    }
    private long job(Object o)throws Exception{return field(o.getClass(),"job").getInt(o);}
    private long gen(Object o)throws Exception{return field(o.getClass(),"generation").getInt(o);}
    private long first(Object o)throws Exception{return field(o.getClass(),"firstCurrentElapsed").getLong(o);}
    private long last(Object o)throws Exception{return field(o.getClass(),"lastCertifiedCurrentElapsed").getLong(o);}
    private int completed(Object o)throws Exception{return field(o.getClass(),"completedCount").getInt(o);}
    private boolean certified(Object o,long span)throws Exception{return first(o)>=0&&last(o)>=first(o)&&last(o)-first(o)>=span&&field(o.getClass(),"initialReads").getInt(o)==19&&completed(o)>=4;}
    private JSONObject ownerPoint(String event,Object o)throws Exception{return point().put("event",event).put("ownerJob",job(o)).put("ownerGeneration",gen(o));}
    private JSONObject currentPoint(String event,Object o)throws Exception{
        long f=first(o),l=last(o),claim=claimElapsed(o,o.getClass()),acq=acquisitionElapsed(o,o.getClass());int count=completed(o);
        return ownerPoint(event,o).put("firstCurrentElapsed",f).put("lastCertifiedCurrentElapsed",l).put("claimElapsed",claim).put("acquisitionElapsed",acq).put("completed",count).put("initialReads",19).put("defaultValidated",true);
    }
    private void checkRevoked(Object lease)throws Exception{
        Class<?> lc=lease.getClass();need(clean(lc,lease)&&field(lc,"rollingCleanup").getBoolean(lease),"old cleanup barrier");
        Object s=field(lc,"source").get(lease),k=field(lc,"socket").get(lease),w=field(lc,"worker").get(lease);need(s!=null&&k!=null&&w!=null,"old native identities");
        java.lang.reflect.Method sc=s.getClass().getDeclaredMethod("current");sc.setAccessible(true);
        java.lang.reflect.Method kc=k.getClass().getDeclaredMethod("currentSession");kc.setAccessible(true);
        need(sc.invoke(s)==null&&((Long)kc.invoke(k)).longValue()==0L,"old current source/socket not revoked");
    }
    private void distinct(java.util.List<Object> history,Object fresh)throws Exception{
        for(Object old:history)for(String f:new String[]{"source","worker","socket"}){Object n=field(fresh.getClass(),f).get(fresh);need(n!=null&&n!=field(old.getClass(),f).get(old),"new actual "+f+" identity");}
    }
    private Object recover(Context context,AtomicBoolean owner,Object lease,Object plan,boolean wire,Network priorNetwork,long globalStart,boolean cutDone,java.util.List<Object> history)throws Exception{
        Observation before=observe(owner);need(before.lease==null&&!before.owner&&before.sourcePlan== (wire?null:plan)&&before.wirePlan==(wire?plan:null),"original plan and released typed owner");checkRevoked(lease);
        long notBefore=field(plan.getClass(),"notBefore").getLong(plan);need(notBefore>before.at,"actual original quiet not before observation");
        need(wire?before.wireRetries==0:before.sourceRenewals==0,"original one-use retries");
        if(wire)need(field(plan.getClass(),"attempt").getInt(plan)==1,"original wire first retry");
        emitEvent(ownerPoint(wire?"wire_plan_seen":"source_plan_seen",lease).put("notBefore",notBefore).put("oldCleanup",true).put("oldOwnerReleased",true).put("sourceRevoked",true).put("socketRevoked",true).put("attempt",1).put("defaultValidated",validated(context)));
        Object fresh=null;boolean restored=!wire;long until=Math.min(notBefore+15000L,globalStart+(cutDone?END_LATEST:CUT_LATEST));
        while(SystemClock.elapsedRealtime()<until){
            if(wire&&!restored&&validated(context)){restored=true;emitEvent(point().put("event","actual_network_restored").put("defaultValidated",true));}
            if(!wire)need(validated(context)&&priorNetwork.equals(network(context)),"actual default changed during source quiet");
            Observation o=observe(owner);Object selected=wire?o.wirePlan:o.sourcePlan;need((wire?o.sourcePlan:o.wirePlan)==null,"wrong recovery kind");
            if(o.at<notBefore)need(!o.owner&&o.lease==null&&selected==plan,"original quiet violated");
            if(o.lease!=null){need(o.at>=notBefore&&o.lease!=lease&&o.owner&&selected==null&&restored&&validated(context),"fresh typed owner acquired prematurely");fresh=o.lease;need(wire?o.wireRetries==1:o.sourceRenewals==1,"exact original retry count");break;}
            Thread.sleep(100L);
        }
        need(fresh!=null&&job(fresh)>job(lease)&&gen(fresh)==gen(lease),"original auto-claim missing or outside fixed study window");
        emitEvent(ownerPoint("fresh_owner_claimed",fresh).put("kind",wire?"WIRE_ENDED":"FIXED_ESCAPE").put("notBefore",notBefore).put("claimElapsed",claimElapsed(fresh,fresh.getClass())).put("defaultValidated",true));
        long acquireUntil=Math.min(SystemClock.elapsedRealtime()+850000L,globalStart+(cutDone?END_LATEST:CUT_LATEST));
        while(SystemClock.elapsedRealtime()<acquireUntil){
            Observation o=observe(owner);need(o.owner&&o.lease==fresh&&o.sourcePlan==null&&o.wirePlan==null,"fresh original owner terminated before certified current");
            need(validated(context),"fresh actual validated default");if(!wire)need(priorNetwork.equals(network(context)),"natural source changed actual default");
            if(certified(fresh,0L)){distinct(history,fresh);emitEvent(currentPoint("epoch_current",fresh));return fresh;}
            Thread.sleep(100L);
        }
        throw new IllegalStateException("fresh actual current missing inside fixed study window");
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
            while(SystemClock.elapsedRealtime()<until){AtomicBoolean b=new AtomicBoolean();main(()->b.set(field(cls,"ready").getBoolean(pane)));if(b.get()){ready=true;break;}Thread.sleep(100L);}need(ready,"actual original pane not ready");
            main(()->{Button b=(Button)field(cls,"dualRefresh").get(pane);need(!b.isEnabled()&&"".equals(field(cls,"riskDraft").get(pane)),"empty profile guard");cls.getMethod("setRiskDraft",String.class).invoke(pane,LAB_PROFILE);need(b.isEnabled()&&b.performClick(),"actual original dual button click");});
            Object lease=field(cls,"foregroundLease").get(pane);need(lease!=null,"normal typed lease created");AtomicBoolean owner=(AtomicBoolean)field(cls,"OWNER").get(null);
            long start=awaitCurrent(lease,lease.getClass(),owner,0L);Network active=network(context);need(active!=null&&validated(context),"actual default network");
            emitEvent(currentPoint("epoch_current",lease).put("studyStartElapsed",start).put("studyTargetElapsed",start+END_TARGET));
            java.util.List<Object> history=new java.util.ArrayList<>();history.add(lease);boolean cutDone=false,naturalDone=false;
            while(SystemClock.elapsedRealtime()<=start+END_LATEST){
                Observation o=observe(owner);need(o.wirePlan==null,"unscheduled wire recovery");
                if(!cutDone)need(o.at<=start+CUT_LATEST,"original wire-cut deadline missed");
                if(o.sourcePlan!=null){need(!naturalDone&&!o.owner&&o.lease==null,"unexpected/repeated natural renewal");
                    if(!cutDone)need(o.at<start+CUT_TARGET,"natural outage overlaps mandatory wire time");
                    lease=recover(context,owner,lease,o.sourcePlan,false,active,start,cutDone,history);history.add(lease);naturalDone=true;continue;}
                if(o.lease==null&&!o.owner){need(o.running,"original terminal owner ended without allowed recovery");Thread.sleep(50L);continue;}
                need(o.lease==lease&&o.owner&&validated(context)&&active.equals(network(context)),"unexpected typed owner or validated-network change");
                if(!cutDone&&o.at>=start+CUT_TARGET&&certified(lease,240000L)){
                    JSONObject cut=currentPoint("cut_request",lease).put("studyTargetElapsed",start+END_TARGET);long cutPoint=cut.getJSONObject("point").getLong("elapsed"),prior=cut.getLong("lastCertifiedCurrentElapsed");
                    need(cutPoint<=start+CUT_LATEST,"cut request late");if(prior>cutPoint||cutPoint-prior>2000L){Thread.sleep(50L);continue;}
                    emitEvent(cut);emit("NTS_NORMAL_120M_CUT_READY");cutDone=true;
                    long cutElapsed=cut.getJSONObject("point").getLong("elapsed");until=cutElapsed+20000L;boolean lost=false;
                    while(SystemClock.elapsedRealtime()<until){if(!validated(context)){emitEvent(point().put("event","actual_network_lost").put("defaultValidated",false));lost=true;break;}Thread.sleep(50L);}need(lost,"actual Android validated default loss not witnessed");
                    Object plan=null;until=cutElapsed+90000L;
                    while(SystemClock.elapsedRealtime()<until){Observation x=observe(owner);need(x.sourcePlan==null,"source plan cannot substitute real wire");if(x.wirePlan!=null){need(x.lease==null&&!x.owner,"wire plan before revocation");plan=x.wirePlan;break;}Thread.sleep(50L);}need(plan!=null,"actual wire plan missing");
                    lease=recover(context,owner,lease,plan,true,active,start,true,history);history.add(lease);active=network(context);need(active!=null&&validated(context),"actual new wire network");continue;
                }
                if(cutDone&&last(lease)>=start+END_TARGET&&last(lease)<=start+END_LATEST&&certified(lease,240000L)){
                    JSONObject end=currentPoint("study_end",lease).put("studyTargetElapsed",start+END_TARGET);emitEvent(end);
                    final Object finalLease=lease;main(()->{need(field(cls,"foregroundLease").get(pane)==finalLease&&owner.get()&&field(cls,"pendingSourceRecovery").get(pane)==null&&field(cls,"pendingRollingRecovery").get(pane)==null,"exact typed owner before actual stop");Button b=(Button)field(cls,"dualRefresh").get(pane);need(b.isEnabled()&&b.performClick(),"actual stop dual");});
                    until=SystemClock.elapsedRealtime()+45000L;while(owner.get()&&SystemClock.elapsedRealtime()<until)Thread.sleep(100L);
                    Observation f=observe(owner);need(!f.owner&&f.lease==null&&f.sourcePlan==null&&f.wirePlan==null&&clean(lease.getClass(),lease)&&field(lease.getClass(),"rollingCleanup").getBoolean(lease),"final actual cleanup and no retry");
                    emitEvent(ownerPoint("final_cleanup",lease).put("ownerReleased",true).put("nativeActive",false).put("noRetry",true).put("sourceRenewals",f.sourceRenewals).put("wireRetries",f.wireRetries));
                    emit("NORMAL_FOREGROUND_MULTI120_OBSERVED ready=false publish=false");result.putString("stream","\nNORMAL_FOREGROUND_MULTI120_OBSERVED ready=false publish=false\n");finish(Activity.RESULT_OK,result);return;
                }
                Thread.sleep(50L);
            }
            throw new IllegalStateException("strict certified end not reached inside original window");
        }catch(Throwable e){result.putString("stream","\nNORMAL_FOREGROUND_MULTI120_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");finish(Activity.RESULT_CANCELED,result);}
    }
}
