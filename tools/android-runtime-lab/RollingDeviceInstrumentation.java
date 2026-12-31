package org.btcaipro.rollinglab;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.content.Context;
import android.os.Bundle;
import android.os.SystemClock;
import android.os.ParcelFileDescriptor;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.view.View;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.TextView;
import java.lang.reflect.*;
import java.io.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONTokener;
import org.json.JSONObject;

/** Separate disposable-signed instrumentation; offline fixtures and online evidence are distinct. */
public final class RollingDeviceInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.previewhistory";
    private static final String PROFILE="{\"capital\":\"20000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private Object pane;
    private Class<?> type;
    private Activity a;
    private int checks;
    private boolean online;
    private ConnectivityManager connectivity;
    private String lastTrace="";
    private boolean evidenceHook;
    @Override public void onCreate(Bundle b){super.onCreate(b);online="true".equals(b.getString("online"));start();}
    interface Work {void run() throws Exception;}
    void main(Work w)throws Exception{
        AtomicReference<Throwable> error=new AtomicReference<>();
        runOnMainSync(()->{try{w.run();}catch(Throwable t){error.set(t);}});
        if(error.get()!=null)throw new Exception(error.get());
    }
    Object field(String n)throws Exception{Field f=type.getDeclaredField(n);f.setAccessible(true);return f.get(pane);}
    void check(boolean v,String n){if(!v)throw new AssertionError(n);checks++;System.out.println("ROLLING_CHECK "+n);}
    String status()throws Exception{
        AtomicReference<String> r=new AtomicReference<>();main(()->r.set(((TextView)field("status")).getText().toString()));return r.get();
    }
    String js(String expression)throws Exception{
        CompletableFuture<String> r=new CompletableFuture<>();
        main(()->((WebView)field("web")).evaluateJavascript(expression,r::complete));
        return r.get(30,TimeUnit.SECONDS);
    }
    String strategy()throws Exception{
        Object v=new JSONTokener(js("typeof strategy==='undefined'?'':strategy.textContent")).nextValue();
        return v instanceof String?(String)v:"";
    }
    void waitStatus(String label,long ms)throws Exception{
        long end=SystemClock.elapsedRealtime()+ms;
        while(SystemClock.elapsedRealtime()<end){if(status().contains(label))return;Thread.sleep(200);}
        throw new AssertionError("missing "+label+"; actual "+status());
    }
    String networkState(){
        Network n=connectivity.getActiveNetwork();
        NetworkCapabilities c=n==null?null:connectivity.getNetworkCapabilities(n);
        return n==null?"none":n+" validated="+(c!=null&&c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED))+
            " wifi="+(c!=null&&c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI))+
            " cell="+(c!=null&&c.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR));
    }
    void trace(String label,String state){traceNetwork(label,state,networkState());}
    void traceNetwork(String label,String state,String network){
        String line=label+" network="+network+" status="+state.replace('\n','|');
        if(line.equals(lastTrace))return;
        lastTrace=line;
        System.out.println("ROLLING_REAL_STATE wall="+System.currentTimeMillis()+" mono="+SystemClock.elapsedRealtime()+" "+line);
    }
    void stableNetworkBeforeClick()throws Exception{
        // Pre-test setup only. The activity has not clicked, and sends no
        // analysis REST/WS traffic here. Avoid racing immediate radio setup
        // with first admission; actual OS loss remains tested after admission.
        long until=SystemClock.elapsedRealtime()+40000L;
        StableNetworkWindow stability=new StableNetworkWindow();
        while(SystemClock.elapsedRealtime()<until){
            long now=SystemClock.elapsedRealtime();
            String state=networkState();traceNetwork("preflight","",state);
            if(stability.observe(now,state)){
                AtomicReference<String> current=new AtomicReference<>();
                java.util.concurrent.atomic.AtomicBoolean clicked=new java.util.concurrent.atomic.AtomicBoolean();
                main(()->{
                    String actual=networkState();current.set(actual);
                    traceNetwork("preflight_click","",actual);
                    // If the default changed during the UI handoff, remain
                    // inside the same original bounded preflight. No analysis
                    // receives any request until this exact check succeeds.
                    long clickAt=SystemClock.elapsedRealtime();
                    if(clickAt>=until||!actual.equals(state)||!stability.observe(clickAt,actual))return;
                    check(true,"actual_network_state");
                    type.getMethod("setRiskDraft",String.class).invoke(pane,PROFILE);
                    Button b=(Button)field("dualRefresh");check(b.isEnabled(),"actual_native_dual_button_enabled");
                    check(b.performClick(),"actual_native_dual_button_clicked");
                    clicked.set(true);
                });
                if(clicked.get())return;
                stability.observe(SystemClock.elapsedRealtime(),current.get());
            }
            Thread.sleep(250L);
        }
        throw new AssertionError("initial default network never stable: "+networkState());
    }
    String waitSnapshot(String previous,long ms)throws Exception{
        long end=SystemClock.elapsedRealtime()+ms;String last="";
        while(SystemClock.elapsedRealtime()<end){
            String state=status();trace("await",state);
            last=strategy();
            // A real terminal state is an immediate failed test, not a reason
            // to wait/retry silently. A scheduled fresh recovery is not terminal.
            if(state.contains("持续会话已结束；"))
                throw new AssertionError("real snapshot absent: "+state+" "+last);
            if(last.contains("本分钟独立实时分析快照")&&last.contains("1w")&&last.contains("多周期共振")&&!last.equals(previous)){
                System.out.println("ROLLING_REAL_SNAPSHOT wall="+System.currentTimeMillis()+" mono="+SystemClock.elapsedRealtime()+" "+last.replace('\n','|'));
                return last;
            }
            Thread.sleep(250);
        }
        throw new AssertionError("real snapshot absent: "+status()+" "+last);
    }
    String shell(String command)throws Exception{
        try(ParcelFileDescriptor fd=getUiAutomation().executeShellCommand(command);
            InputStream in=new ParcelFileDescriptor.AutoCloseInputStream(fd);
            ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[2048];int n;while((n=in.read(b))!=-1)out.write(b,0,n);
            return out.toString("UTF-8");
        }
    }
    void offline()throws Exception{
        Class<?> socketClass=Class.forName("expo.modules.btclocalanalysis.PublicObservationSocket",true,getTargetContext().getClassLoader());
        Constructor<?> ctor=socketClass.getDeclaredConstructor(boolean.class);ctor.setAccessible(true);
        Object transport=ctor.newInstance(true); // unopened; no public request
        Method close=socketClass.getDeclaredMethod("close");close.setAccessible(true);
        Method receipt=socketClass.getDeclaredMethod("terminationSummary");receipt.setAccessible(true);
        close.invoke(transport);
        String firstClose=(String)receipt.invoke(transport);
        check(firstClose!=null&&firstClose.contains("cause=OWNER_CLOSE")&&firstClose.contains("phase=initial")&&firstClose.contains("frames=0"),
            "actual_native_first_close_receipt");
        close.invoke(transport);
        check(firstClose.equals(receipt.invoke(transport)),"actual_native_first_close_immutable");
        js("window.beginClosedFeed(901);window.beginLiveEvidence(901,"+JSONObject.quote(PROFILE)+",false,false,true);true");
        String create="(()=>{const at=Date.now();return {at,as_of:at-100,reason:'关键周期冲突',periods:[-1,0,1,1,0,0,-1,0],families:[0,0,0,0,0,0]}})()";
        js("window.rollingAnalysis(902,"+create+");true");
        check(!strategy().contains("关键周期冲突"),"wrong_run");
        js("window.rollingAnalysis(901,"+create+");true");
        String shown=strategy();
        check(shown.contains("关键周期冲突")&&shown.contains("1w")&&shown.contains("多周期共振")&&shown.contains("非可执行策略"),"actual_webview_bounded_summary_fixture");
        js("window.rollingDisplay(901,'checking');true");
        check(!strategy().contains("关键周期冲突"),"actual_webview_gate_revokes");
        js("window.rollingAnalysis(901,{..."+create+",ticket:'DO_NOT_RENDER'});true");
        check(!strategy().contains("DO_NOT_RENDER")&&!strategy().contains("关键周期冲突"),"actual_webview_extra_field_block");
        js("window.rollingAnalysis(901,{..."+create+",at:Date.now()-3000,as_of:Date.now()-3100});true");
        check(!strategy().contains("关键周期冲突"),"actual_webview_old_receipt_block");
        js("window.rollingAnalysis(901,"+create+");window.clearRollingAnalysis(901);true");
        check(!strategy().contains("关键周期冲突"),"actual_webview_native_invalidation");
        js("window.endRollingRun(901);true");
        check(!strategy().contains("关键周期冲突"),"actual_webview_end_run");
        // Exercise the actual candidate's pinned synthetic SQLite self-test,
        // using its real native button and worker, under the offline firewall.
        main(()->{
            Button b=(Button)field("storageCheck");
            check(b.isEnabled(),"actual_native_storage_selftest_enabled");
            check(b.performClick(),"actual_native_storage_selftest_clicked");
        });
        waitStatus("存储自检通过（模拟）",60000L);
        check(status().contains("6个回滚时序与5个隔离提交时序断点均拒绝")&&
            status().contains("独立测试数据库已清理")&&status().contains("未发布真实策略"),
            "actual_native_sqlite_guarded_atomic_rollback");
        File dbdir=getTargetContext().getDatabasePath("btc-local-selftest-probe.db").getParentFile();
        File[] files=dbdir.listFiles((dir,name)->name.startsWith("btc-local-selftest-"));
        check(files!=null&&files.length==0,"actual_native_isolated_database_cleanup");
    }
    void installEvidenceHook()throws Exception{
        File old=new File(getTargetContext().getFilesDir(),"rolling-public-initial.json");
        if(old.exists()&&!old.delete())throw new IOException("old fixture");
        String source;
        try(InputStream in=getContext().getAssets().open("rolling-public-evidence-hook.js");
            ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] bytes=new byte[4096];int n;
            while((n=in.read(bytes))!=-1)out.write(bytes,0,n);
            source=out.toString("UTF-8");
        }
        check("true".equals(js(source)),"actual_public_evidence_observer");
        evidenceHook=true;
    }
    void savePublicEvidence()throws Exception{
        if(!evidenceHook)return;
        // This is AFTER online verdict/stop, never inside an admission deadline.
        int size=Integer.parseInt(js("window.rollingLabEvidenceSize()"));
        if(size==0){System.out.println("ROLLING_PUBLIC_EVIDENCE absent (initial worker message not reached)");return;}
        if(size<0||size>16*1024*1024)throw new IOException("public evidence size");
        File dest=new File(getTargetContext().getFilesDir(),"rolling-public-initial.json");
        File tmp=new File(dest.getParentFile(),dest.getName()+".tmp");
        StringBuilder body=new StringBuilder(size);
        for(int from=0;from<size;from+=32768){
            int end=Math.min(size,from+32768);
            Object value=new JSONTokener(js("window.rollingLabEvidenceChunk("+from+","+end+")")).nextValue();
            if(!(value instanceof String)||((String)value).length()!=end-from)throw new IOException("public evidence chunk");
            body.append((String)value);
        }
        try(FileOutputStream out=new FileOutputStream(tmp)){
            out.write(body.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }
        if(!tmp.renameTo(dest))throw new IOException("public evidence commit");
        js("window.rollingLabEvidenceClear()");
        System.out.println("ROLLING_PUBLIC_EVIDENCE captured bytes="+dest.length());
    }
    void online(ConnectivityManager cm)throws Exception{
        installEvidenceHook();
        stableNetworkBeforeClick();
        String first=waitSnapshot(null,240000L);
        String second=waitSnapshot(first,130000L);
        check(!first.equals(second),"two_distinct_current_minute_snapshots");
        // Actual OS network loss, not an injected socket or strategy receipt.
        long fault=SystemClock.elapsedRealtime();
        shell("cmd connectivity airplane-mode enable");shell("svc wifi disable");shell("svc data disable");
        try{
            long end=SystemClock.elapsedRealtime()+30000L;
            while(SystemClock.elapsedRealtime()<end&&cm.getActiveNetwork()!=null)Thread.sleep(250);
            check(cm.getActiveNetwork()==null,"actual_network_lost");
            long revokeEnd=SystemClock.elapsedRealtime()+15000L;
            while(strategy().contains("本分钟独立实时分析快照")&&SystemClock.elapsedRealtime()<revokeEnd)Thread.sleep(150);
            check(!strategy().contains("本分钟独立实时分析快照"),"old_snapshot_revoked_on_actual_network_loss");
            Thread.sleep(10000L);
            check(!strategy().contains("本分钟独立实时分析快照"),"no_snapshot_during_offline");
        }finally{shell("cmd connectivity airplane-mode disable");shell("svc wifi enable");shell("svc data enable");}
        long restored=SystemClock.elapsedRealtime();
        String after=waitSnapshot(second,600000L);
        check(!after.equals(first)&&!after.equals(second),"fresh_snapshot_after_actual_network_return");
        check(status().contains("已重新独立准入")&&status().contains("中断"),"native_recovery_evidence_visible");
        System.out.println("ROLLING_REAL_INTERRUPT fault_elapsed="+fault+" radios_restored_elapsed="+restored+" first_recovered_snapshot_elapsed="+SystemClock.elapsedRealtime()+" "+status());
        main(()->((Button)field("dualRefresh")).performClick());
        check(!strategy().contains("本分钟独立实时分析快照"),"explicit_stop_revokes");
    }
    @Override public void onStart(){
        Bundle out=new Bundle();
        try{
            Context ctx=getTargetContext();
            check(PKG.equals(ctx.getPackageName()),"target_identity");
            check(ctx.getPackageManager().getPackageInfo(PKG,0).getLongVersionCode()==17,"actual_version_17");
            ConnectivityManager cm=(ConnectivityManager)ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            connectivity=cm;
            if(!online)check(cm.getActiveNetwork()==null,"actual_network_state");
            else trace("online_before_launch","");
            // Do not require online default at this instant: shell dumpsys
            // can briefly show cellular while the app's UID has no default.
            // The original 40s preflight and 10s validated stable window is
            // mandatory immediately before the real click, not bypassed.
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);if(i==null)throw new AssertionError("launcher");
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);a=startActivitySync(i);waitForIdleSync();
            type=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,ctx.getClassLoader());
            main(()->{pane=type.getConstructor(Context.class).newInstance(a);a.setContentView((View)pane);});
            waitStatus("本地观察，需等待行情核对",30000);
            if(online){online(cm);savePublicEvidence();}else offline();
            out.putString("stream","\n"+(online?"ROLLING_ANDROID_ONLINE_PASS":"ROLLING_WEBVIEW_OFFLINE_PASS")+" checks="+checks+"\n");
            finish(Activity.RESULT_OK,out);
        }catch(Throwable e){
            if(online&&evidenceHook){
                try{savePublicEvidence();}catch(Throwable diagnostic){System.out.println("ROLLING_PUBLIC_EVIDENCE export failed: "+diagnostic.getClass().getSimpleName());}
            }
            e.printStackTrace();out.putString("stream","\nROLLING_DEVICE_FAIL "+e+"\n");
            finish(Activity.RESULT_CANCELED,out);
        }
    }
}
