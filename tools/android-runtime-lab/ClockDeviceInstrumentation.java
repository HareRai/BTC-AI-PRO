package org.btcaipro.clocklab;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.content.Context;
import android.os.Bundle;
import android.os.SystemClock;
import android.net.ConnectivityManager;
import android.view.View;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.TextView;
import java.lang.reflect.*;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;

/** Separate signed test APK, offline synthetic receipts only; never included in the app. */
public final class ClockDeviceInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.previewstable";
    private static final String FUTURE="实时准入未通过：实时行情未就绪 · 逐笔成交时间比采集时间晚 709 毫秒，禁止使用未来报价\n仅为本次采集证据；真实策略发布未开放。";
    private Object pane;
    private Class<?> type;
    private Activity a;
    private int checks;
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
    interface Work { void run() throws Exception; }
    void main(Work w)throws Exception{
        AtomicReference<Throwable> error=new AtomicReference<>();
        runOnMainSync(()->{try{w.run();}catch(Throwable t){error.set(t);}});
        if(error.get()!=null)throw new Exception(error.get());
    }
    Object field(String name)throws Exception{Field f=type.getDeclaredField(name);f.setAccessible(true);return f.get(pane);}
    String status()throws Exception{AtomicReference<String> s=new AtomicReference<>();main(()->s.set(((TextView)field("status")).getText().toString()));return s.get();}
    void check(boolean v,String name){if(!v)throw new AssertionError(name);checks++;System.out.println("CLOCK_CHECK "+name);}
    void waitStatus(String text,long millis)throws Exception{
        long until=SystemClock.elapsedRealtime()+millis;
        String s="";
        do{s=status();if(s.contains(text))return;Thread.sleep(100);}while(SystemClock.elapsedRealtime()<until);
        throw new AssertionError("missing "+text+"; got "+s);
    }
    void receipt(String value,boolean badAnchor)throws Exception{receipt(value,badAnchor,false);}
    void receipt(String value,boolean badAnchor,boolean bracketMode)throws Exception{
        main(()->{
            WebView web=(WebView)field("web");
            Method show=null;
            for(Method m:type.getDeclaredMethods())if(m.getName().equals("showLiveReceipt")&&m.getParameterCount()==(bracketMode?12:11))show=m;
            if(show==null)throw new AssertionError("native receipt method missing");
            show.setAccessible(true);
            final Method method=show;
            int gen=(Integer)field("generation"),job=(Integer)field("job");
            long now=System.currentTimeMillis(),mono=SystemClock.elapsedRealtime();
            web.evaluateJavascript("window.liveDiagnosticReceipt=()=>"+JSONObject.quote(value),raw->{
                try{
                    Object[] args={gen,job,now,"独立模拟测试",19,null,null,null,now-(badAnchor?1000:0),mono};
                    args=java.util.Arrays.copyOf(args,method.getParameterCount());
                    args[10]=bracketMode?"完整时钟证据 · 模拟终态，无真实网络证据。":"REST收发时钟证据 · 模拟终态，无实际REST证据。";
                    if(bracketMode)args[11]=false;
                    method.invoke(pane,args);
                }
                catch(Exception e){throw new IllegalStateException(e);}
            });
        });
    }
    void buttons(boolean pending)throws Exception{
        main(()->{
            Button b=(Button)field("liveRefresh"),r=(Button)field("refresh"),s=(Button)field("storageCheck");
            check((pending?"取消时钟核验":"实时行情准入核验（不发布）").contentEquals(b.getText())&&b.isEnabled(),"button_state_"+pending);
            if(pending)check(!r.isEnabled()&&!s.isEnabled(),"other_actions_disabled");
        });
    }
    @Override public void onStart(){
        Bundle out=new Bundle();
        try{
            Context ctx=getTargetContext();
            check(PKG.equals(ctx.getPackageName()),"target_identity");
            check(ctx.getPackageManager().getPackageInfo(PKG,0).getLongVersionCode()==12,"actual_version_12");
            // Driver disables both radios before invocation; no synthetic request leaves the emulator.
            ConnectivityManager cm=(ConnectivityManager)ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            check(cm.getActiveNetwork()==null,"offline_no_active_network");
            Intent i=ctx.getPackageManager().getLaunchIntentForPackage(PKG);
            if(i==null)throw new AssertionError("missing launcher");
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            a=startActivitySync(i);
            waitForIdleSync();
            type=Class.forName("expo.modules.btclocalanalysis.ClosedAnalysisPane",true,ctx.getClassLoader());
            main(()->{pane=type.getConstructor(Context.class).newInstance(a);a.setContentView((View)pane);});
            waitStatus("本地观察，需等待行情核对",30000);
            receipt("实时核验未通过：其他错误",false);
            waitStatus("其他错误",4000);buttons(false);
            check(status().contains("1.0.0-rc.5 (12)"),"display_actual_manifest");
            main(()->{
                Button bracket=(Button)field("bracketRefresh");
                check(bracket.isEnabled()&&"完整时钟证据核验（不发布）".contentEquals(bracket.getText()),"bracket_button_enabled");
            });
            receipt(FUTURE,false,true);
            waitStatus("完整时钟证据 · 模拟终态",4000);
            check(status().contains(FUTURE),"bracket_receipt_retains_original_deny");
            main(()->check(field("clockProbe")==null,"bracket_suppresses_extra_probe"));
            receipt(FUTURE,true);
            waitStatus("原采集终点与当前时钟不连续",4000);buttons(false);
            check(status().contains(FUTURE),"bad_anchor_retains_original_failure");
            receipt(FUTURE,false);
            waitStatus("独立时钟核验进行中",4000);buttons(true);
            check(status().contains(FUTURE),"original_deny_during_diagnostic");
            main(()->((Button)field("liveRefresh")).performClick());
            waitStatus("独立时钟核验已取消",2000);buttons(false);
            Thread.sleep(4500);
            check(status().contains("独立时钟核验已取消")&&status().contains(FUTURE),"cancel_no_stale_callback");
            // Actual shared quota forbids a second start inside 60 seconds.
            receipt(FUTURE,false);
            waitStatus("冷却、限额或其他任务占用",4000);
            check(status().contains(FUTURE),"cooldown_retains_deny");
            Thread.sleep(61000);
            receipt(FUTURE,false);
            waitStatus("独立时钟核验进行中",4000);buttons(true);
            waitStatus("独立时钟核验停止",17000);buttons(false);
            check(status().contains(FUTURE)&&status().contains("原行情仍阻断"),"offline_transport_preserves_deny");
            Thread.sleep(61000);
            main(()->{
                Button b=(Button)field("bracketRefresh"),r=(Button)field("refresh"),l=(Button)field("liveRefresh"),st=(Button)field("storageCheck");
                check(b.isEnabled(),"bracket_available_after_cooldown");
                b.performClick();
                check("取消完整时钟证据核验".contentEquals(b.getText())&&!r.isEnabled()&&!l.isEnabled()&&!st.isEnabled(),"bracket_exclusive_owner");
                b.performClick();
            });
            waitStatus("完整时钟证据核验已取消",4000);
            Thread.sleep(4500);
            check(status().contains("完整时钟证据核验已取消"),"bracket_cancel_no_stale_receipt");
            main(()->check(field("bracketProbe")==null,"bracket_cancel_closes_reader"));
            out.putString("stream","CLOCK_DEVICE_PASS checks="+checks+"\n");
            finish(Activity.RESULT_OK,out);
        }catch(Throwable t){out.putString("stream","CLOCK_DEVICE_FAIL "+t+"\n");finish(Activity.RESULT_CANCELED,out);}
    }
}
