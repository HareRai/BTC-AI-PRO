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
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import android.util.Base64;
import org.json.JSONTokener;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;
import org.json.JSONArray;
import android.os.ParcelFileDescriptor;

/** Separate signed test APK, offline synthetic receipts only; never included in the app. */
public final class ClockDeviceInstrumentation extends Instrumentation {
    private static final String PKG="com.btcaipro.app.previewhistory";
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
    String js(String expression)throws Exception{
        CompletableFuture<String> result=new CompletableFuture<>();
        main(()->((WebView)field("web")).evaluateJavascript(expression,result::complete));
        return result.get(35,TimeUnit.SECONDS);
    }
    String jsString(String expression)throws Exception{
        Object parsed=new JSONTokener(js(expression)).nextValue();
        return parsed instanceof String?(String)parsed:null;
    }
    JSONObject fixture()throws Exception{
        try(InputStream in=getContext().getAssets().open("reference-fixture.json");
            ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] bytes=new byte[8192];int n;
            while((n=in.read(bytes))!=-1){if(out.size()+n>2097152)throw new IOException("fixture size");out.write(bytes,0,n);}
            return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
        }
    }
    String encoded(JSONObject packet){
        return Base64.encodeToString(packet.toString().getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP);
    }
    void referenceNow(long simulated)throws Exception{
        js("window.__referenceLabNow="+simulated+";true");
    }
    void sendPrefix(int id,JSONObject packet,JSONObject proof,boolean optin)throws Exception{
        referenceNow(packet.getLong("wall")+200);
        js("window.beginClosedFeed("+id+");window.beginLiveEvidence("+id+",'',false,"+optin+");window.beginLivePrefix("+id+","+JSONObject.quote(proof.toString())+");true");
        String data=encoded(packet);int total=(data.length()+32767)/32768;
        for(int n=0;n<total;n++){
            String c=data.substring(n*32768,Math.min(data.length(),(n+1)*32768));
            js("window.pushLivePrefixChunk("+id+","+n+","+total+","+JSONObject.quote(c)+");true");
        }
        js("window.finishLivePrefix("+id+");true");
    }
    void fullRaw(int id,JSONObject packet,JSONObject periods,boolean optin)throws Exception{
        referenceNow(packet.getLong("wall")+200);
        js("window.beginClosedFeed("+id+");window.beginLiveEvidence("+id+",'',false,"+optin+");true");
        java.util.Iterator<String> keys=periods.keys();
        while(keys.hasNext()){
            String k=keys.next();
            js("window.pushClosedFeed("+id+","+JSONObject.quote(k)+","+JSONObject.quote(periods.getJSONArray(k).toString())+",'');true");
        }
        // Real native chunk bridge, not a fabricated WebView receipt.
        main(()->{
            Method method=type.getDeclaredMethod("chunks",int.class,String.class,boolean.class);
            method.setAccessible(true);method.invoke(pane,id,encoded(packet),false);
        });
    }
    String fullReference(int id,JSONObject packet,JSONObject evidence,long delay)throws Exception{
        referenceNow(packet.getLong("wall")+delay);
        // Exercise actual APK native-to-WebView chunk bridge and real
        // local Python/WASM clock reference on a synthetic frozen packet.
        main(()->{
            Method method=type.getDeclaredMethod("referenceChunks",int.class,String.class,String.class);
            method.setAccessible(true);method.invoke(pane,id,encoded(packet),evidence.toString());
        });
        return jsString("window.liveDiagnosticReceipt("+id+")");
    }
    JSONArray realTimingFixtures()throws Exception{
        // Generated from the emulator's real clock by the host immediately before
        // this run. Only synthetic rows; outside the production APK and WebView.
        try(ParcelFileDescriptor fd=getUiAutomation().executeShellCommand("cat /data/local/tmp/btc-reference-device-timing.json");
            InputStream in=new ParcelFileDescriptor.AutoCloseInputStream(fd);
            ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];int n;
            while((n=in.read(b))!=-1){if(out.size()+n>6000000)throw new IOException("timing fixture size");out.write(b,0,n);}
            return new JSONArray(new String(out.toByteArray(),StandardCharsets.UTF_8));
        }
    }
    void waitWall(long target)throws Exception{
        long end=SystemClock.elapsedRealtime()+180000;
        while(System.currentTimeMillis()<target && SystemClock.elapsedRealtime()<end){
            Thread.sleep(Math.min(100,Math.max(1,target-System.currentTimeMillis())));
        }
        if(System.currentTimeMillis()<target)throw new AssertionError("real clock deadline not reached");
    }
    void waitRealEngine()throws Exception{
        // Native onPageFinished can occur before asynchronous Pyodide boot
        // completes. Wait for the production engine, not just the native text.
        long limit=SystemClock.elapsedRealtime()+30000;
        String statusText="";
        do {
            statusText=jsString("(()=>{try{return document.querySelector('#status').textContent || ''}catch{return ''}})()");
            if(statusText!=null && statusText.startsWith("已加载") &&
                "true".equals(js("typeof pythonRuntime !== 'undefined' && !!pythonRuntime && typeof window.beginClockReference==='function'"))) {
                check(true,"real_python_engine_loaded");
                return;
            }
            Thread.sleep(100);
        } while(SystemClock.elapsedRealtime()<limit);
        throw new AssertionError("real Python engine not loaded: "+statusText);
    }
    long realWebClock()throws Exception{
        // The Java dispatch time is not the WebView execution time. Compare
        // the real JS timestamp against the native request/response bracket.
        long before=System.currentTimeMillis(),m0=SystemClock.elapsedRealtime();
        String raw=jsString("JSON.stringify({wall:Date.now(),native:Function.prototype.toString.call(Date.now).includes('[native code]')})");
        long after=System.currentTimeMillis(),m1=SystemClock.elapsedRealtime();
        JSONObject a=new JSONObject(raw);
        long wall=a.getLong("wall"),rtt=m1-m0;
        System.out.println("CLOCK_REAL_CLOCK_SAMPLE "+new JSONObject().put("native_before",before).put("webview_wall",wall)
            .put("native_after",after).put("rtt_ms",rtt).put("date_native",a.getBoolean("native")));
        check(a.getBoolean("native")&&rtt>=0&&rtt<=1000&&wall>=before-50&&wall<=after+50
            &&Math.abs((after-before)-rtt)<=100,"webview_native_wall_bracket");
        return wall;
    }
    void verifyUnfrozenTiming()throws Exception{
        waitRealEngine();
        JSONArray fixtures=realTimingFixtures();
        check(fixtures.length()==3,"three_real_clock_full_payloads");
        long first=realWebClock();
        Thread.sleep(100);
        check(realWebClock()>first,"webview_real_wall_clock");
        // Measure actual bridge enqueue/finish and actual Python/WASM. A separate
        // negative test deliberately delays return after real work, never freezes Date.now.
        js("window.__labBegin=window.beginClockReference;window.__labFinish=window.finishClockReference;"+
            "window.__labReplay=clockReferenceReplay;window.beginClockReference=(...a)=>{window.__labTiming.begin=Date.now();return window.__labBegin(...a)};"+
            "window.finishClockReference=(...a)=>{window.__labTiming.finishStart=Date.now();try{return window.__labFinish(...a)}finally{window.__labTiming.finishEnd=Date.now()}};"+
            "clockReferenceReplay=(...a)=>{let s=performance.now();window.__labTiming.wasmStart=Date.now();let x=window.__labReplay(...a);"+
            "window.__labTiming.wasmMs=performance.now()-s;window.__labTiming.wasmEnd=Date.now();"+
            "if(window.__labTiming.delayUntil){let end=performance.now()+8000;while(Date.now()<window.__labTiming.delayUntil&&performance.now()<end){}}return x};true");
        try {
            for(int i=0;i<3;i++){
                JSONObject f=fixtures.getJSONObject(i),packet=f.getJSONObject("packet"),periods=f.getJSONObject("periods"),proof=f.getJSONObject("evidence");
                int id=920+i*2;long wall=packet.getLong("wall");
                check(packet.getJSONArray("frames").length()==1918 && periods.getJSONArray("1m").getJSONObject(0).getJSONArray("rows").length()==499
                    && periods.getJSONArray("1w").getJSONObject(0).getJSONArray("rows").length()==342,"full_payload_"+i);
                check(System.currentTimeMillis()<wall+1000,"clock_fixture_not_already_old_"+i);
                waitWall(wall+100);
                long rawStart=SystemClock.elapsedRealtime();
                fullRaw(id,packet,periods,true);
                check(jsString("window.liveDiagnosticReceipt("+id+")").contains("实时准入未通过"),"unfrozen_raw_still_refused_"+i);
                long rawMs=SystemClock.elapsedRealtime()-rawStart;
                check(System.currentTimeMillis()<wall+15000,"raw_within_15s_real_"+i);
                js("window.__labTiming={delayUntil:"+(i==2?wall+32100:0)+"};true");
                waitWall(wall+(i==1?32100:26500));
                long nativeWall=System.currentTimeMillis(),nativeMono=SystemClock.elapsedRealtime();
                String receipt=fullReference(id,packet,proof,nativeWall-wall);
                long callback=SystemClock.elapsedRealtime()-nativeMono;
                JSONObject times=new JSONObject(jsString("JSON.stringify(window.__labTiming)"));
                long begin=times.getLong("begin"),finishStart=times.getLong("finishStart"),finishEnd=times.getLong("finishEnd");
                check(begin>=nativeWall-100 && finishStart>=begin && finishEnd>=finishStart,"real_bridge_timing_order_"+i);
                System.out.println("CLOCK_REAL_TIMING "+new JSONObject().put("case",i).put("frames",1918)
                    .put("raw_ms",rawMs).put("packet_bytes",packet.toString().getBytes(StandardCharsets.UTF_8).length)
                    .put("freeze_to_native_ms",nativeWall-wall).put("native_callback_ms",callback)
                    .put("freeze_to_begin_ms",begin-wall).put("chunk_ms",finishStart-begin)
                    .put("wasm_ms",times.optDouble("wasmMs",0)).put("freeze_to_finish_ms",finishEnd-wall)
                    .put("forced_real_delay",i==2));
                String closedText=jsString("document.querySelector('#closed-feed').textContent");
                if(i==0){
                    check(finishStart-wall<32000&&finishEnd-wall<=32000&&times.getDouble("wasmMs")>0
                        &&receipt.contains("独立收盘历史分析8/8周期通过")&&receipt.contains("238条时间不确定")
                        &&closedText.contains("499 根已收盘K线")&&closedText.contains("342 根已收盘K线"),
                        "unfrozen_full_history_below_deadline");
                    check(jsString("document.querySelector('#strategy-observation').textContent").contains("不评估策略或生成策略单"),"unfrozen_history_no_strategy");
                    // New generation gets no prior result even when old native
                    // chunks arrive after cancel/restart and before its own feed.
                    js("window.cancelClosedFeed();window.beginClosedFeed("+(id+1)+");window.beginLiveEvidence("+(id+1)+",'',false,true);true");
                    check(fullReference(id,packet,proof,System.currentTimeMillis()-wall)==null
                        &&jsString("window.liveDiagnosticReceipt("+(id+1)+")")==null
                        &&!jsString("document.querySelector('#closed-feed').textContent").contains("冻结快照"),"unfrozen_cancel_restart_old_chunks_rejected");
                }else if(i==1){
                    check(finishStart-wall>32000&&!times.has("wasmMs")&&receipt.contains("过期或不完整")
                        &&!closedText.contains("冻结快照"),"unfrozen_expired_before_wasm");
                }else{
                    check(finishStart-wall<32000&&times.getDouble("wasmMs")>0&&finishEnd-wall>32000
                        &&receipt.contains("条件校时历史核验未通过")&&!closedText.contains("冻结快照"),"unfrozen_crossed_deadline_after_real_wasm");
                }
                js("window.cancelClosedFeed();true");
            }
        } finally {
            js("window.beginClockReference=window.__labBegin;window.finishClockReference=window.__labFinish;clockReferenceReplay=window.__labReplay;"+
               "delete window.__labBegin;delete window.__labFinish;delete window.__labReplay;delete window.__labTiming;window.cancelClosedFeed();true");
        }
    }
    void verifyReferencePath()throws Exception{
        JSONObject f=fixture(),prefix=f.getJSONObject("prefix"),pre=f.getJSONObject("pre"),
            packet=f.getJSONObject("packet"),periods=f.getJSONObject("periods"),proof=f.getJSONObject("evidence");
        // Test-only deterministic wall clock inside this WebView, restored
        // before original UI/owner/cancellation tests. No production hooks.
        js("window.__referenceLabDateNow=Date.now;window.__referenceLabNow=Date.now();Date.now=()=>window.__referenceLabNow;true");
        try{
            sendPrefix(901,prefix,pre,false);
            check(jsString("window.livePrefixReceipt(901)").contains("超前557ms"),"actual_strict_prefix_refuses_557ms");
            sendPrefix(902,prefix,pre,true);
            check("条件校时继续读取".equals(jsString("window.livePrefixReceipt(902)")),"actual_provisional_reference_collection");
            JSONObject wrong=new JSONObject(pre.toString()).put("session",99);
            sendPrefix(903,prefix,wrong,true);
            check(jsString("window.livePrefixReceipt(903)").contains("超前557ms"),"wrong_session_preserves_raw_deny");
            fullRaw(904,packet,periods,true);
            check(jsString("window.liveDiagnosticReceipt(904)").contains("实时准入未通过"),"actual_raw_full_deny");
            String output=fullReference(904,packet,proof,19000);
            check(output.contains("实时准入未通过")&&output.contains("条件校时后历史采集核验通过")&&output.contains("不发布"),"actual_dual_bound_historical_pass_not_publish");
            fullRaw(905,packet,periods,true);
            JSONObject missing=new JSONObject(proof.toString()).put("post",new org.json.JSONArray());
            check(fullReference(905,packet,missing,19000).contains("条件校时历史核验未通过"),"missing_post_denied");
            fullRaw(906,packet,periods,true);
            check(fullReference(906,packet,proof,32001).contains("过期或不完整"),"stale_reference_denied");
            fullRaw(907,packet,periods,false);
            check(!fullReference(907,packet,proof,19000).contains("条件校时后历史采集核验通过"),"ordinary_path_never_corrected");
            JSONObject future=new JSONObject(packet.toString());
            org.json.JSONArray frames=future.getJSONArray("frames");
            JSONObject last=frames.getJSONObject(frames.length()-1);
            JSONObject tick=new JSONObject(last.getString("raw"));
            tick.getJSONArray("data").getJSONObject(0).put("T",future.getLong("wall")+5000L);
            last.put("raw",tick.toString());
            fullRaw(908,future,periods,true);
            check(fullReference(908,future,proof,19000).contains("条件校时历史核验未通过"),"genuine_future_trade_denied");
            fullRaw(909,packet,periods,true);
            js("window.cancelClosedFeed();true");
            check(fullReference(909,packet,proof,19000)==null,"cancel_rejects_stale_generation");
            JSONObject archive=f.getJSONObject("closed_packet"), archiveBars=f.getJSONObject("closed_periods"),
                archiveProof=f.getJSONObject("closed_evidence");
            fullRaw(910,archive,archiveBars,true);
            String archiveResult=fullReference(910,archive,archiveProof,19000);
            check(archiveResult.contains("实时准入未通过")&&archiveResult.contains("独立收盘历史分析8/8周期通过")
                &&archiveResult.contains("238条时间不确定")&&archiveResult.contains("不发布策略"),"actual_238_uncertain_closed_history_only");
            String closedText=jsString("document.querySelector('#closed-feed').textContent");
            check(closedText.contains("冻结快照，非实时")&&closedText.contains("1w：")&&closedText.contains("1m：")
                &&closedText.contains("240 根已收盘K线"),"actual_eight_period_historical_trends");
            check(jsString("document.querySelector('#strategy-observation').textContent").contains("不评估策略或生成策略单"),
                "actual_history_no_strategy");
            JSONObject noPost=new JSONObject(archiveProof.toString()).put("post",new org.json.JSONArray());
            fullRaw(911,archive,archiveBars,true);
            check(fullReference(911,archive,noPost,19000).contains("条件校时历史核验未通过")
                &&!jsString("document.querySelector('#closed-feed').textContent").contains("冻结快照"),"missing_post_no_history");
            JSONObject archiveFuture=new JSONObject(archive.toString());
            org.json.JSONArray arcFrames=archiveFuture.getJSONArray("frames");
            JSONObject arcLast=arcFrames.getJSONObject(arcFrames.length()-1);
            JSONObject arcTick=new JSONObject(arcLast.getString("raw"));
            arcTick.getJSONArray("data").getJSONObject(0).put("T",archiveFuture.getLong("wall")+5000L);
            arcLast.put("raw",arcTick.toString());
            fullRaw(912,archiveFuture,archiveBars,true);
            check(fullReference(912,archiveFuture,archiveProof,19000).contains("条件校时历史核验未通过")
                &&!jsString("document.querySelector('#closed-feed').textContent").contains("冻结快照"),"genuine_future_no_history");
        }finally{js("Date.now=window.__referenceLabDateNow;delete window.__referenceLabDateNow;delete window.__referenceLabNow;window.cancelClosedFeed();true");}
    }
    JSONObject independentHistoryFixture()throws Exception{
        try(InputStream in=getContext().getAssets().open("closed-recovery-fixture.json");
            ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1){if(out.size()+n>2000000)throw new IOException("history fixture size");out.write(b,0,n);}
            return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
        }
    }
    void independentHistory(int id,JSONObject payload)throws Exception{
        js("window.beginClosedFeed("+id+");window.markClosedRecovery("+id+");true");
        JSONObject periods=payload.getJSONObject("periods");
        java.util.Iterator<String> keys=periods.keys();
        while(keys.hasNext()){
            String k=keys.next();
            js("window.pushClosedFeed("+id+","+JSONObject.quote(k)+","+JSONObject.quote(periods.getJSONArray(k).toString())+",'');true");
        }
        js("window.finishClosedFeed("+id+","+payload.getLong("at")+","+JSONObject.quote(payload.getJSONObject("recovery").toString())+");true");
    }
    void verifyIndependentRecoveryUI()throws Exception{
        JSONObject payload=independentHistoryFixture();
        // Clearly synthetic archive logic separate from the unfrozen timing
        // tests above. Actual bundled Python/WASM and production renderer.
        js("window.__historyDateNow=Date.now;Date.now=()=>"+(payload.getLong("at")+100)+";true");
        try{
            independentHistory(950,payload);
            String h=jsString("document.querySelector('#closed-feed').textContent");
            check(h.contains("独立历史复核通过")&&h.contains("冻结快照，非实时")&&h.contains("1m：")&&h.contains("1w：")
                &&h.contains("499 根已收盘K线")&&h.contains("342 根已收盘K线")&&h.contains("未使用被拒绝WS行情值"),"actual_recovery_eight_frozen_periods");
            check(jsString("document.querySelector('#strategy-observation').textContent").contains("未评估策略")
                &&jsString("document.querySelector('#live-diagnostic').textContent").contains("实时准入未通过"),"actual_recovery_no_live_or_strategy");
            JSONObject missing=new JSONObject(payload.toString());missing.getJSONObject("periods").remove("5m");
            independentHistory(951,missing);
            check(jsString("document.querySelector('#closed-feed').textContent").contains("独立历史复核未通过"),"actual_recovery_missing_pair_denied");
            JSONObject wrong=new JSONObject(payload.toString());wrong.getJSONObject("recovery").put("start",payload.getJSONObject("recovery").getLong("priorReceipt")+299999);
            independentHistory(952,wrong);
            check(jsString("document.querySelector('#closed-feed').textContent").contains("独立历史复核未通过"),"actual_recovery_early_denied");
        }finally{js("Date.now=window.__historyDateNow;delete window.__historyDateNow;window.cancelClosedFeed();true");}
    }
    void explicitHistory(int id,JSONObject payload)throws Exception{
        js("window.beginIndependentHistory("+id+");true");
        JSONObject periods=payload.getJSONObject("periods");
        java.util.Iterator<String> keys=periods.keys();
        while(keys.hasNext()){
            String k=keys.next();
            js("window.pushClosedFeed("+id+","+JSONObject.quote(k)+","+JSONObject.quote(periods.getJSONArray(k).toString())+",'');true");
        }
        js("window.finishIndependentHistory("+id+","+payload.getLong("at")+","+JSONObject.quote(payload.getJSONObject("history").toString())+");true");
    }
    void verifyExplicitHistoryUI()throws Exception{
        JSONObject payload=independentHistoryFixture();
        long start=payload.getJSONObject("recovery").getLong("start");
        payload.remove("recovery");payload.put("history",new JSONObject().put("start",start));
        // Fixture date only for synthetic archive data, not real timing tests.
        js("window.__manualHistoryDate=Date.now;Date.now=()=>"+(payload.getLong("at")+100)+";true");
        try{
            explicitHistory(960,payload);
            String h=jsString("document.querySelector('#closed-feed').textContent");
            check(h.contains("独立历史核验通过")&&h.contains("冻结快照，非实时")&&h.contains("1m：")&&h.contains("1w：")
                &&h.contains("499 根已收盘K线")&&h.contains("342 根已收盘K线")&&h.contains("未使用WS行情或风控输入"),"actual_independent_eight_frozen_periods");
            check(jsString("document.querySelector('#strategy-observation').textContent").contains("未评估策略")
                &&jsString("document.querySelector('#live-diagnostic').textContent").contains("未进行实时准入核验"),"actual_independent_no_live_or_strategy");
            JSONObject missing=new JSONObject(payload.toString());missing.getJSONObject("periods").remove("5m");
            explicitHistory(961,missing);
            check(jsString("document.querySelector('#closed-feed').textContent").contains("独立历史核验未通过"),"actual_independent_missing_denied");
            JSONObject wrong=new JSONObject(payload.toString());wrong.getJSONObject("history").put("start",payload.getLong("at")+1);
            explicitHistory(962,wrong);
            check(jsString("document.querySelector('#closed-feed').textContent").contains("独立历史核验未通过"),"actual_independent_early_denied");
            js("window.beginIndependentHistory(963);window.finishClosedFeed(963,"+payload.getLong("at")+");window.cancelClosedFeed();window.finishIndependentHistory(963,"+payload.getLong("at")+",'{}');true");
            check(!jsString("document.querySelector('#closed-feed').textContent").contains("核验通过"),"actual_independent_wrong_mode_cancel_denied");
        }finally{js("Date.now=window.__manualHistoryDate;delete window.__manualHistoryDate;window.cancelClosedFeed();true");}
    }
    void verifyExplicitHistoryButton()throws Exception{
        // Actual UI entry offline; no fake successful online acquisition.
        Thread.sleep(61000);
        main(()->{
            Button r=(Button)field("refresh"),l=(Button)field("liveRefresh"),b=(Button)field("bracketRefresh");
            check(r.isEnabled()&&"独立历史收盘核验（不发布）".contentEquals(r.getText()),"actual_independent_button");
            r.performClick();
            check(!r.isEnabled()&&!l.isEnabled()&&!b.isEnabled()&&field("liveSocket")==null&&field("bracketProbe")==null,"actual_independent_exclusive_no_socket");
        });
        waitStatus("独立历史核验未完成",125000);
        check(status().contains("不显示部分结果")&&status().contains("不发布策略"),"actual_independent_offline_denied");
        main(()->check(field("liveSocket")==null&&field("bracketProbe")==null,"actual_independent_offline_no_socket"));
    }
    void verifyBracketRecoverySchedule()throws Exception{
        // Make a test-only typed regression from fresh local time, then exercise
        // the actual native planner/arm/cancel entry on the offline emulator.
        main(()->{
            ClassLoader loader=type.getClassLoader();
            Class<?> guard=Class.forName("expo.modules.btclocalanalysis.FormingVolumeStop",true,loader);
            Object stop=guard.getConstructor().newInstance();
            Method observe=guard.getMethod("observe",String.class,long.class,String.class,long.class,int.class);
            long wall=System.currentTimeMillis()-1500,opening=wall-Math.floorMod(wall,60000L);
            observe.invoke(stop,"1m",opening,"5.2",wall-1>=opening?wall-1:wall,81);
            observe.invoke(stop,"1m",opening,"5.1",wall,82);
            Object regression=guard.getMethod("regression").invoke(stop);
            check(regression!=null,"actual_typed_volume_regression");
            Class<?> planner=Class.forName("expo.modules.btclocalanalysis.LiveRecoveryWindow",true,loader);
            Method plan=planner.getMethod("planForMode",boolean.class,boolean.class,boolean.class,boolean.class,boolean.class,
                long.class,int.class,String.class,regression.getClass());
            Object recovery=plan.invoke(null,true,false,false,true,false,SystemClock.elapsedRealtime(),9,
                "synthetic 1m volume decrease",regression);
            check(recovery!=null&&(Boolean)planner.getMethod("historicalOnly").invoke(recovery),"actual_bracket_plan_history_only");
            Method last=type.getDeclaredMethod("lastAcquisitionStart");last.setAccessible(true);
            Method arm=type.getDeclaredMethod("armRecovery",int.class,int.class,planner,long.class);arm.setAccessible(true);
            arm.invoke(pane,(Integer)field("generation"),(Integer)field("job"),recovery,(Long)last.invoke(null));
            Button live=(Button)field("liveRefresh"),bracket=(Button)field("bracketRefresh"),closedButton=(Button)field("refresh");
            check("取消自动复核".contentEquals(live.getText())&&live.isEnabled()&&!bracket.isEnabled()&&!closedButton.isEnabled()
                &&field("liveSocket")==null,"actual_volume_schedule_exclusive_foreground");
            live.performClick();
            check(field("pendingRecovery")==null&&field("liveSocket")==null,"actual_cancel_history_before_any_read");
        });
        check(status().contains("已取消自动复核")&&status().contains("不发布策略"),"actual_cancel_preserves_block");
    }
    @Override public void onStart(){
        Bundle out=new Bundle();
        try{
            Context ctx=getTargetContext();
            check(PKG.equals(ctx.getPackageName()),"target_identity");
            check(ctx.getPackageManager().getPackageInfo(PKG,0).getLongVersionCode()==16,"actual_version_16");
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
            verifyUnfrozenTiming();
            verifyReferencePath();
            verifyIndependentRecoveryUI();
            verifyExplicitHistoryUI();
            receipt("实时核验未通过：其他错误",false);
            waitStatus("其他错误",4000);buttons(false);
            check(status().contains("1.0.0-rc.9 (16)"),"display_actual_manifest");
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
            verifyBracketRecoverySchedule();
            verifyExplicitHistoryButton();
            out.putString("stream","CLOCK_REFERENCE_DEVICE_PASS checks="+checks+"\n");
            finish(Activity.RESULT_OK,out);
        }catch(Throwable t){out.putString("stream","CLOCK_DEVICE_FAIL "+t+"\n");finish(Activity.RESULT_CANCELED,out);}
    }
}

