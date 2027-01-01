package expo.modules.btclocalanalysis;

import android.content.Context;
import android.content.SharedPreferences;
import android.provider.Settings;
import android.graphics.Color;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.math.BigDecimal;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import org.json.JSONTokener;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.net.Uri;
import android.view.MotionEvent;
import android.view.ViewParent;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONArray;
import org.json.JSONObject;

/** Isolated closed-bar observer. It does not open a ticker socket or publish plans. */
public final class ClosedAnalysisPane extends LinearLayout {
    private static final String ORIGIN = "appassets.androidplatform.net";
    private static final String ENTRY = "https://" + ORIGIN + "/index.html";
    private static final Set<String> ROLLING_NEEDS=new HashSet<>(Arrays.asList("period:1m","period:5m","period:15m","period:30m","period:1h","period:4h","period:1d","period:1w","risk:contracts","risk:premiumIndex","risk:fundingRate"));
    private static final String[] PERIODS = {"1w","1d","4h","1h","30m","15m","5m","1m"};
    private static final long[] PERIOD_MS = {604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L,60000L};
    private static final Set<String> FILES = new HashSet<>(Arrays.asList(
        "index.html","lab.css","lab.js","live-pane.js","risk-worker.js","lab.py","closed_feed.py","source-subset.json","risk-subset.json",
        "annotated_types-0.7.0-py3-none-any.whl","typing_extensions-4.15.0-py3-none-any.whl",
        "typing_inspection-0.4.2-py3-none-any.whl","pydantic_core-2.41.5-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
        "pydantic-2.12.5-py3-none-any.whl",
        "pyodide.js","pyodide.mjs","pyodide.asm.mjs","pyodide.asm.wasm","python_stdlib.zip","pyodide-lock.json"));
    private static final AtomicBoolean OWNER = new AtomicBoolean(false);
    private static long lastStart = -60000;
    private static long rateLimitedUntil;
    private static long rollingQuietUntil;
    private static RollingVolumeFence volumeFence;
    private static long volumeQuietUntil;
    private static boolean cooldownLoaded;
    private static int bootCount(Context context){
        try{return Settings.Global.getInt(context.getContentResolver(),Settings.Global.BOOT_COUNT,-1);}
        catch(RuntimeException failure){return -1;}
    }
    private static SharedPreferences cooldownPrefs(Context context){
        return context.getApplicationContext().getSharedPreferences("public_analysis_quota_v1",Context.MODE_PRIVATE);
    }
    private static synchronized void restoreRateLimit(Context context){
        if(cooldownLoaded)return;
        cooldownLoaded=true;
        try{
            SharedPreferences prefs=cooldownPrefs(context);
            int boot=bootCount(context);
            long now=SystemClock.elapsedRealtime(),duration=prefs.getLong("duration",0L);
            rateLimitedUntil=ClosedPairPolicy.restoreCooldown(now,boot,prefs.getInt("boot",-1),
                prefs.getLong("deadline",0L),duration);
            if(rateLimitedUntil>now && boot>=0)
                prefs.edit().putInt("boot",boot).putLong("deadline",rateLimitedUntil).commit();
            else if(rateLimitedUntil<=now)prefs.edit().clear().commit();
        }catch(RuntimeException failure){
            rateLimitedUntil=ClosedPairPolicy.cooldownUntil(SystemClock.elapsedRealtime(),0L,ClosedPairPolicy.MIN_RATE_COOLDOWN_MS);
        }
    }
    private synchronized void pauseAfterRateLimit(long now,long duration) {
        synchronized(ClosedAnalysisPane.class){
            rateLimitedUntil=ClosedPairPolicy.cooldownUntil(now,rateLimitedUntil,duration);
            try{
                cooldownPrefs(getContext()).edit().putInt("boot",bootCount(getContext()))
                    .putLong("deadline",rateLimitedUntil).putLong("duration",Math.max(ClosedPairPolicy.MIN_RATE_COOLDOWN_MS,rateLimitedUntil-now)).commit();
            }catch(RuntimeException failure){/* Keep in-process cooldown even if persistence fails. */}
        }
    }
    private static synchronized long rateWait(long now) { return Math.max(0L,rateLimitedUntil-now); }
    private static synchronized boolean claim(long now) {
        if (now < rateLimitedUntil || now < rollingQuietUntil || now - lastStart < 60000 || !OWNER.compareAndSet(false,true)) return false;
        lastStart=now;return true;
    }
    private static synchronized void markAcquisitionStart(long now) { lastStart=now; }
    private static synchronized long lastAcquisitionStart(){return lastStart;}
    private static synchronized void markRollingEnd(long now){
        // Stop/restart must not reset the rolling sliding 95s HTTP budget.
        markAcquisitionStart(now);rollingQuietUntil=now+ClosedPairPolicy.LIVE_BUDGET_MS;
    }
    private static synchronized long rollingWait(long now){return Math.max(0L,rollingQuietUntil-now);}


    private static android.content.SharedPreferences volumePrefs(Context context){
        return context.getApplicationContext().getSharedPreferences("rolling_volume_incident_v1",Context.MODE_PRIVATE);
    }
    private static synchronized void restoreVolumeFence(Context context){
        if(volumeFence!=null)return;
        try{volumeFence=RollingVolumeFence.restore(volumePrefs(context).getString("coordinates",""));}
        catch(RuntimeException e){volumeFence=new RollingVolumeFence();volumeFence.block();}
        // On process restoration, a recent incident must still satisfy a
        // monotonic quiet window. Wall time alone cannot accelerate recovery.
        if(!volumeFence.snapshot().isEmpty()&&!volumeFence.ready(System.currentTimeMillis()))
            volumeQuietUntil=SystemClock.elapsedRealtime()+RollingVolumeFence.QUIET_MS;
    }
    private static synchronized boolean persistVolumeFence(Context context){
        try{
            if(volumePrefs(context).edit().putString("coordinates",volumeFence.serialize()).commit())return true;
        }catch(RuntimeException ignored){}
        volumeFence.block();return false;
    }
    private static synchronized void rememberVolumeIncident(Context context,FormingVolumeStop.Regression regression){
        if(regression==null)return;
        restoreVolumeFence(context);
        String prior=volumeFence.serialize();
        volumeFence.add(regression.affectedPeriod(),regression.affectedOpen(),regression.receivedWall());
        if(!prior.equals(volumeFence.serialize()))
            volumeQuietUntil=SystemClock.elapsedRealtime()+RollingVolumeFence.QUIET_MS;
        persistVolumeFence(context);
    }
    private static synchronized long volumeWait(long wall,long elapsed){
        if(volumeFence==null||volumeFence.blocked())return Long.MAX_VALUE;
        return Math.max(volumeFence.remaining(wall),Math.max(0L,volumeQuietUntil-elapsed));
    }
    private static synchronized boolean volumeReady(long wall){return volumeWait(wall,SystemClock.elapsedRealtime())==0L;}
    private static String volumeWaitText(){
        long wait=volumeWait(System.currentTimeMillis(),SystemClock.elapsedRealtime());
        return wait==Long.MAX_VALUE?"异常隔离记录无法核实，禁止实时准入。":wait>0L?
            "受影响K线须收盘并完成完整冷却，至少再等待 "+((wait+999L)/1000L)+" 秒。":"必须全新会话独立核对受影响已收盘K线。";
    }
    private static synchronized java.util.List<RollingVolumeFence.Incident> volumeSnapshot(){
        return volumeFence.snapshot();
    }
    private static java.util.List<String> recoveryCoordinates(JSONArray a)throws org.json.JSONException{
        if(a.length()>RollingVolumeFence.MAX)throw new IllegalArgumentException("volume proof size");
        java.util.ArrayList<String> out=new java.util.ArrayList<>();
        for(int i=0;i<a.length();i++){
            Object value=a.get(i);
            if(!(value instanceof String)||!((String)value).matches("(1m|5m|15m|30m|1h|4h|1d|1w):[0-9]{13}"))throw new IllegalArgumentException("volume proof coordinate");
            out.add((String)value);
        }
        return out;
    }
    private static synchronized boolean completeVolumeRecovery(Context context,java.util.List<RollingVolumeFence.Incident> incidents,
            JSONObject first)throws org.json.JSONException{
        if(incidents.isEmpty())return !first.has("volume_recovery")&&volumeFence.snapshot().isEmpty()&&!volumeFence.blocked();
        JSONObject proof=first.getJSONObject("volume_recovery");
        if(proof.length()!=2||!volumeFence.clear(incidents,recoveryCoordinates(proof.getJSONArray("confirmed")),
                recoveryCoordinates(proof.getJSONArray("outside"))))return false;
        return persistVolumeFence(context);
    }
    private final Handler ui = new Handler(Looper.getMainLooper());
    private ExecutorService executor;
    private WebView web;
    private final Button refresh, liveRefresh, storageCheck, bracketRefresh, rollingRefresh, dualRefresh;
    private boolean rollingRunning; // UI-thread only
    private int rollingRetries;
    private long rollingOutageStart=-1L,rollingLastDecisionMinute=Long.MIN_VALUE;
    private String rollingRecoveryNote="";
    private void resetRollingMetrics(){
        rollingOutageStart=-1L;rollingLastDecisionMinute=Long.MIN_VALUE;rollingRecoveryNote="";
    }
    private boolean rollingDual; // explicit UI selection, never inferred from failed data
    private RollingReconnectPolicy.Plan pendingRollingRecovery;
    private volatile PublicObservationSocket liveSocket;
    private String riskDraft="";
    // UI-thread only, never serialized or carried into a new acquisition.
    private LiveRecoveryWindow pendingRecovery;
    private volatile PublicClockReader clockProbe; // display-only foreground auxiliary task
    private volatile PublicClockReader bracketProbe; // only explicitly requested, same foreground owner
    private String clockBaseReceipt="";
    private final TextView status;
    private final TextView frozenView;
    private volatile NtsForegroundLease foregroundLease;
    private NtsSourceTurnoverPolicy.Plan pendingSourceRecovery;
    private int sourceRenewals;
    private boolean dark, ready;
    private volatile int generation;
    private int job;

    public ClosedAnalysisPane(Context context) {
        super(context);
        restoreRateLimit(context);restoreVolumeFence(context);
        setOrientation(VERTICAL);
        status = new TextView(context);
        frozenView=new TextView(context);frozenView.setVisibility(GONE);
        status.setText("正在加载本地分析引擎。");
        refresh = new Button(context);
        refresh.setText("独立历史收盘核验（不发布）");
        refresh.setEnabled(false);
        refresh.setOnClickListener(v -> poll(false));
        liveRefresh=new Button(context);
        liveRefresh.setText("实时行情准入核验（不发布）");
        liveRefresh.setEnabled(false);
        liveRefresh.setOnClickListener(v -> {
            if(pendingRecovery!=null){
                String diagnostic=pendingRecovery.firstDiagnostic();
                cancelPendingRecovery();enable(ready);
                status.setText("已取消自动复核；上次异常仍有效，不发布策略。"+diagnostic);
            }else if(clockProbe!=null){
                String prior=clockBaseReceipt;cancelClockProbe();enable(ready);
                status.setText(prior+"\n独立时钟核验已取消；原行情拒绝保持有效。");
            }else poll(true);
        });
        rollingRefresh=new Button(context);
        rollingRefresh.setText("持续实时分析核验（不发布）");
        rollingRefresh.setEnabled(false);
        rollingRefresh.setOnClickListener(v->{
            if(rollingRunning){
                if(rollingDual)return;
                rollingRunning=false;cancelPendingRollingRecovery();generation++;closeLive();send("window.cancelClosedFeed?.()");
                enable(ready);status.setText("持续会话已停止；所有实时结果失效，不发布策略。");
            }else if(!riskDraft.isEmpty()){rollingRetries=0;resetRollingMetrics();rollingDual=false;poll(true,null,false,true);}
        });
        dualRefresh=new Button(context);
        dualRefresh.setText("双通道持续实时分析（不发布策略单）");
        dualRefresh.setEnabled(false);
        dualRefresh.setOnClickListener(v->{
            if(rollingRunning){
                if(!rollingDual)return;
                rollingRunning=false;cancelPendingRollingRecovery();generation++;closeLive();send("window.cancelClosedFeed?.()");
                enable(ready);status.setText("双通道持续会话已停止；全部实时结果失效，不发布策略。");
            }else if(!riskDraft.isEmpty()){rollingRetries=0;sourceRenewals=0;resetRollingMetrics();rollingDual=true;poll(true,null,false,true);}
        });
        bracketRefresh=new Button(context);
        bracketRefresh.setText("完整时钟证据核验（不发布）");
        bracketRefresh.setEnabled(false);
        bracketRefresh.setOnClickListener(v->{
            if(bracketProbe!=null){
                generation++;cancelBracketProbe();closeLive();
                send("window.cancelClosedFeed?.()");enable(ready);
                status.setText("完整时钟证据核验已取消；不发布策略。");
            }else if(riskDraft.isEmpty())poll(true,null,true);
        });
        storageCheck=new Button(context);
        storageCheck.setText("存储自检（模拟，独立数据库）");
        storageCheck.setEnabled(false);
        storageCheck.setOnClickListener(v->runStorageSelfTest());
        addView(refresh,new LayoutParams(-1,-2));
        addView(liveRefresh,new LayoutParams(-1,-2));
        addView(dualRefresh,new LayoutParams(-1,-2));
        addView(rollingRefresh,new LayoutParams(-1,-2));
        addView(bracketRefresh,new LayoutParams(-1,-2));
        addView(storageCheck,new LayoutParams(-1,-2));
        addView(status,new LayoutParams(-1,-2));
        addView(frozenView,new LayoutParams(-1,-2));
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        executor=Executors.newSingleThreadExecutor();
        ready=false;enable(false);
        web=new WebView(getContext()) {
            // The RN page also scrolls. Give gestures within the report to its
            // WebView, and release the parent on completion/cancellation.
            @Override public boolean dispatchTouchEvent(MotionEvent event) {
                ViewParent parent=getParent();
                int action=event.getActionMasked();
                if(parent!=null&&(action==MotionEvent.ACTION_DOWN||action==MotionEvent.ACTION_MOVE))
                    parent.requestDisallowInterceptTouchEvent(true);
                boolean handled=super.dispatchTouchEvent(event);
                if(parent!=null&&(action==MotionEvent.ACTION_UP||action==MotionEvent.ACTION_CANCEL))
                    parent.requestDisallowInterceptTouchEvent(false);
                return handled;
            }
        };
        web.setVerticalScrollBarEnabled(true);
        web.setScrollbarFadingEnabled(false);
        WebSettings s=web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSupportMultipleWindows(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest request) {return true;}
            @Override public void onPageFinished(WebView v,String url) {
                if(web!=v || !ENTRY.equals(url))return;
                applyTheme();
                ready=true;enable(true);
                status.setText("本地观察，需等待行情核对。不会生成真实策略单。");
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest request) {
                Uri u=request.getUrl();String f=u.getPath();
                if(!"GET".equals(request.getMethod())||!"https".equals(u.getScheme())||
                    !ORIGIN.equals(u.getEncodedAuthority())||u.getEncodedQuery()!=null||
                    f==null||f.length()<2||!FILES.contains(f.substring(1)))return denied();
                f=f.substring(1);
                try {
                    // Each served script/worker has its own restrictive policy.
                    // Worker scripts do not necessarily inherit document CSP.
                    Map<String,String> headers=new HashMap<>();
                    headers.put("Content-Security-Policy","default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; style-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'");
                    headers.put("X-Content-Type-Options","nosniff");
                    headers.put("Cache-Control","no-store");
                    return new WebResourceResponse(mime(f),f.endsWith(".wasm")||f.endsWith(".zip")||f.endsWith(".whl")?null:"UTF-8",
                        200,"OK",headers,getContext().getAssets().open("btc-local/"+f));
                }
                catch(Exception e){return denied();}
            }
        });
        addView(web,new LayoutParams(-1,0,1));
        setDark(dark);
        web.loadUrl(ENTRY);
    }

    @Override protected void onDetachedFromWindow() {
        rollingRunning=false;cancelPendingRollingRecovery();generation++;cancelPendingRecovery();cancelClockProbe();closeLive();riskDraft="";ready=false;enable(false);
        // shutdown (not shutdownNow): a claimed job which has not started yet
        // must still run its finally and release the process-wide owner.
        if(executor!=null){executor.shutdown();executor=null;}
        ui.removeCallbacksAndMessages(null);
        if(web!=null){WebView prior=web;web=null;removeView(prior);prior.stopLoading();prior.destroy();}
        super.onDetachedFromWindow();
    }

    @Override protected void onWindowVisibilityChanged(int visibility) {
        super.onWindowVisibilityChanged(visibility);
        if(visibility!=VISIBLE) {
            rollingRunning=false;cancelPendingRollingRecovery();generation++;cancelPendingRecovery();cancelClockProbe();closeLive();riskDraft="";
            send("window.cancelClosedFeed?.()");
            if(refresh!=null&&liveRefresh!=null&&storageCheck!=null)enable(false);
            if(status!=null)status.setText("页面不可见，已清除分析结果。");
        } else if(refresh!=null&&liveRefresh!=null&&storageCheck!=null) enable(ready);
    }
    public void setRiskDraft(String value){
        // In-memory only. Empty string means no explicit reference profile.
        if(value==null||value.length()>4096)value="";
        if(!riskDraft.equals(value)){
            riskDraft=value;rollingRunning=false;cancelPendingRollingRecovery();generation++;cancelPendingRecovery();cancelClockProbe();closeLive();
            send("window.cancelClosedFeed?.()");
            if(refresh!=null&&liveRefresh!=null&&storageCheck!=null)enable(ready);
        }
    }
    public void setDark(boolean value) {
        dark=value;
        setBackgroundColor(Color.parseColor(dark?"#111F30":"#FFFFFF"));
        status.setTextColor(Color.parseColor(dark?"#E2EAF6":"#263A51"));
        frozenView.setTextColor(Color.parseColor(dark?"#E2EAF6":"#263A51"));
        if(web!=null){web.setBackgroundColor(Color.parseColor(dark?"#111F30":"#FFFFFF"));applyTheme();}
    }
    private void applyTheme(){send("document.documentElement.dataset.theme="+JSONObject.quote(dark?"dark":"light"));}
    private void send(String js){if(web!=null)web.evaluateJavascript(js,null);}
    private static String mime(String f) {
        if(f.endsWith(".wasm"))return "application/wasm";
        if(f.endsWith(".zip")||f.endsWith(".whl"))return "application/zip";
        if(f.endsWith(".js")||f.endsWith(".mjs"))return "application/javascript";
        if(f.endsWith(".html"))return "text/html";
        if(f.endsWith(".css"))return "text/css";
        if(f.endsWith(".json"))return "application/json";
        return "text/plain";
    }
    private static WebResourceResponse denied(){
        return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
    }

    private void enable(boolean value){
        if(rollingRefresh!=null){
            rollingRefresh.setText(rollingRunning&&!rollingDual?"停止持续实时核验":riskDraft.isEmpty()?"持续实时分析（请先选择参考方案）":"持续实时分析核验（不发布）");
            rollingRefresh.setEnabled((rollingRunning&&!rollingDual||!rollingRunning&&value&&!riskDraft.isEmpty()&&pendingRecovery==null&&clockProbe==null&&bracketProbe==null)&&getWindowVisibility()==VISIBLE&&isAttachedToWindow());
        }
        if(dualRefresh!=null){
            dualRefresh.setText(rollingRunning&&rollingDual?"停止双通道持续分析":riskDraft.isEmpty()?"双通道持续分析（请先选择参考方案）":"双通道持续实时分析（不发布策略单）");
            dualRefresh.setEnabled((rollingRunning&&rollingDual||!rollingRunning&&value&&!riskDraft.isEmpty()&&pendingRecovery==null&&clockProbe==null&&bracketProbe==null)&&getWindowVisibility()==VISIBLE&&isAttachedToWindow());
        }
        if(rollingRunning){
            refresh.setEnabled(false);liveRefresh.setEnabled(false);storageCheck.setEnabled(false);bracketRefresh.setEnabled(false);return;
        }
        if(bracketRefresh!=null){
            bracketRefresh.setEnabled((bracketProbe!=null||value&&pendingRecovery==null&&clockProbe==null&&riskDraft.isEmpty())&&getWindowVisibility()==VISIBLE&&isAttachedToWindow());
            bracketRefresh.setText(bracketProbe==null?"完整时钟证据核验（不发布）":"取消完整时钟证据核验");
        }
        if(bracketProbe!=null){refresh.setEnabled(false);liveRefresh.setEnabled(false);storageCheck.setEnabled(false);return;}
        if(pendingRecovery!=null||clockProbe!=null){refresh.setEnabled(false);liveRefresh.setEnabled(true);storageCheck.setEnabled(false);return;}
        refresh.setEnabled(value);liveRefresh.setEnabled(value);
        storageCheck.setEnabled(value&&NativeJournalSelfTest.available(getContext()));
    }
    private void runStorageSelfTest(){
        final ExecutorService pool=executor;
        if(!ready||pool==null||pendingRecovery!=null||clockProbe!=null||bracketProbe!=null||getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
        if(!OWNER.compareAndSet(false,true)){status.setText("已有核验任务，请完成后再试。");return;}
        final int id=generation;
        ++job; // Do not let an earlier asynchronous display receipt overwrite this self-test.
        enable(false);
        status.setText("正在运行明确模拟数据的本机独立存储自检…");
        try{
            pool.execute(()->{
                String result;
                try{result=NativeJournalSelfTest.run(getContext());}
                catch(Exception|LinkageError failure){
                    result="存储自检未通过。未启用真实策略；需检查本机存储兼容性。";
                }
                finally{OWNER.set(false);}
                final String message=result;
                ui.post(()->{
                    if(id!=generation||web==null)return;
                    enable(ready);status.setText(message);
                });
            });
        }catch(RuntimeException e){OWNER.set(false);enable(ready);status.setText("存储自检未能启动。");}
    }
    private void cancelPendingRecovery(){
        if(pendingRecovery!=null){pendingRecovery.cancel();pendingRecovery=null;}
        if(liveRefresh!=null)liveRefresh.setText("实时行情准入核验（不发布）");
    }
    private void cancelBracketProbe(){
        PublicClockReader q=bracketProbe;bracketProbe=null;
        if(q!=null){try{q.close();}catch(RuntimeException ignored){}}
    }
    private void closeLive(){
        cancelBracketProbe();NtsForegroundLease lease=foregroundLease;
        if(lease!=null)lease.cancel();
        if(frozenView!=null){frozenView.setText("");frozenView.setVisibility(GONE);}
        if(lease!=null)lease.displayCleared=true;
        PublicObservationSocket q=liveSocket;if(q!=null)q.close();
    }
    private static String encode(LiveFrameBuffer.Snapshot snapshot,JSONObject riskInputs) throws org.json.JSONException {
        return encode(snapshot,riskInputs,java.util.Collections.emptyList(),false);
    }
    private static String encode(LiveFrameBuffer.Snapshot snapshot,JSONObject riskInputs,
            java.util.List<RollingVolumeFence.Incident> incidents,boolean dual) throws org.json.JSONException {
        JSONArray frames=new JSONArray();
        for(LiveFrameBuffer.Frame f:snapshot.frames)
            frames.put(new JSONObject().put("wall",f.wall).put("elapsed",f.elapsed).put("raw",f.raw));
        JSONObject packet=new JSONObject().put("session",snapshot.session).put("startWall",snapshot.startWall)
            .put("startElapsed",snapshot.startElapsed).put("wall",snapshot.wall).put("elapsed",snapshot.elapsed)
            .put("frames",frames).put("riskInputs",riskInputs);
        if(dual){
            if(!incidents.isEmpty())throw new IllegalArgumentException("legacy volume recovery cannot be cleared by dual mode");
            packet.put("admissionMode",PublicObservationSocket.DUAL_MODE);
        }
        if(!incidents.isEmpty()){
            JSONArray coordinates=new JSONArray();
            for(RollingVolumeFence.Incident incident:incidents)
                coordinates.put(new JSONObject().put("period",incident.period).put("open",incident.open).put("priorReceipt",incident.received));
            packet.put("volumeRecovery",coordinates);
        }
        byte[] bytes=packet.toString().getBytes(StandardCharsets.UTF_8);
        if(bytes.length>12*1024*1024)throw new IllegalArgumentException("采集证据过大");
        return Base64.encodeToString(bytes,Base64.NO_WRAP);
    }
    private void chunks(int run,String captured,boolean second){
        if(second)send("window.beginLiveFinalize?.("+run+")");
        int count=(captured.length()+32767)/32768;
        if(count<1||count>512)return;
        for(int n=0;n<count;n++){
            String chunk=captured.substring(n*32768,Math.min(captured.length(),(n+1)*32768));
            send((second?"window.pushLiveFinalizeChunk?.(":"window.pushLiveEvidenceChunk?.(")+
                run+","+n+","+count+","+JSONObject.quote(chunk)+")");
        }
        send((second?"window.finishLiveFinalize?.(":"window.finishLiveEvidence?.(")+run+")");
    }
    private void referenceChunks(int run,String captured,String reference){
        int count=(captured.length()+32767)/32768;
        if(count<1||count>512||reference==null||reference.length()>8192)return;
        send("window.beginClockReference?.("+run+","+JSONObject.quote(reference)+")");
        for(int n=0;n<count;n++){
            String chunk=captured.substring(n*32768,Math.min(captured.length(),(n+1)*32768));
            send("window.pushClockReferenceChunk?.("+run+","+n+","+count+","+JSONObject.quote(chunk)+")");
        }
        send("window.finishClockReference?.("+run+")");
    }
    private static RestClockLedger.Entry restTimingEntry(String label,JSONObject row){
        if(row==null)return null;
        return new RestClockLedger.Entry(label,row.opt("requested"),row.opt("received"),
            row.opt("requestedElapsed"),row.opt("receivedElapsed"),row.opt("end"));
    }
    // Display only: never a publication/market admission input. A completed
    // receipt is shown above the scrollable WebView even after the old
    // observation expires, and explicitly identified as historical evidence.
    private void showLiveReceipt(int id,int run,long at,String stage,int attempts,
            LiveRecoveryWindow planned,LiveRecoveryWindow previous,FormingVolumeStop.Regression regression,long anchorWall,long anchorElapsed,String restTiming){
        showLiveReceipt(id,run,at,stage,attempts,planned,previous,regression,anchorWall,anchorElapsed,restTiming,true);
    }
    private void showLiveReceipt(int id,int run,long at,String stage,int attempts,
            LiveRecoveryWindow planned,LiveRecoveryWindow previous,FormingVolumeStop.Regression regression,long anchorWall,long anchorElapsed,String restTiming,boolean allowPostAux){
        if(id!=generation||run!=job||web==null)return;
        // Native receipt is available even if the WebView callback is lost.
        // It uses only typed public fields captured before invalidation.
        final String diagnostic=(previous==null?"":previous.firstDiagnostic())
            +(regression==null?"":"\n本轮成交量证据（本机接收）\n"+regression.receipt());
        status.setText((planned!=null?"成交量异常已阻断；前台静候5分钟后最多独立复核一次，可取消。":"实时核验结束，正在显示本次采集结果（不发布）。")+diagnostic);
        web.evaluateJavascript("window.liveDiagnosticReceipt?.("+run+")",raw->{
            if(id!=generation||run!=job||web==null||getWindowVisibility()!=VISIBLE)return;
            // A cancelled or already-started recovery must not be overwritten
            // by the old asynchronous WebView receipt.
            if(planned!=null&&pendingRecovery!=planned)return;
            String receipt="实时核验结果未能显示，未验证通过。";
            try{
                if(raw!=null&&raw.length()<=4096){
                    Object value=new JSONTokener(raw).nextValue();
                    if(value instanceof String&&((String)value).length()>0&&((String)value).length()<=600)
                        receipt=(String)value;
                }
            }catch(Exception ignored){}
            String time=new java.text.SimpleDateFormat("HH:mm:ss",java.util.Locale.ROOT).format(new java.util.Date(at));
            String build=installedVersion();
            String extra=planned!=null?(planned.historicalOnly()?"\n1m成交量倒退已隔离；前台静候至少5分钟且等到安全收盘窗口，仅重新读取已收盘历史一次，实时准入仍阻断。离开页面或取消即停止。":"\n成交量倒退已阻断；前台静候至少5分钟且等到安全收盘窗口后，最多重新完整采集一次。离开页面或点击取消即停止。"):
                previous!=null?"\n第2次独立采集；第1次因成交量倒退阻断（读取尝试 "+previous.firstAttempts+"）："+previous.firstFailure+"；未复用旧行情。":"";
            String terminal="本次实时准入核验 · "+time+"（历史采集，不发布）\n版本 "+build+" · "+stage+" · 读取尝试 "+attempts+"（含本地拦截）\n"+receipt+extra+diagnostic+"\n"+restTiming;
            status.setText(terminal);
            if(allowPostAux&&ClockDiagnosticPolicy.eligible(receipt,riskDraft.isEmpty(),planned!=null||previous!=null))
                beginClockDiagnostic(id,run,terminal,anchorWall,anchorElapsed);
        });
    }
    // Package identity stays stable across upgrade; read installed manifest, not package suffix.
    private String installedVersion(){
        try{
            android.content.pm.PackageInfo p=getContext().getPackageManager().getPackageInfo(getContext().getPackageName(),0);
            if(p.versionName==null||p.versionName.length()>64)return "未知";
            long code=android.os.Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode;
            return code>0?p.versionName+" ("+code+")":"未知";
        }catch(Exception ignored){return "未知";}
    }
    // Independent OS network time is informational only and may be unavailable or imprecise.
    private static String networkClockNote(){
        if(android.os.Build.VERSION.SDK_INT<33)return "系统网络时钟：该Android版本不支持。";
        try{
            long m0=SystemClock.elapsedRealtime(),w0=System.currentTimeMillis();
            long sample=SystemClock.currentNetworkTimeClock().millis();
            long w1=System.currentTimeMillis(),m1=SystemClock.elapsedRealtime();
            if(w0<1500000000000L||w1<w0||sample<1500000000000L||sample>9999999999999L||
                m1<m0||m1-m0>50||Math.abs((w1-w0)-(m1-m0))>5)return "系统网络时钟：读数不可靠。";
            return "系统网络时钟相对手机墙钟 ["+(sample-w1)+", "+(sample-w0)+"]ms（系统读数精度不保证，仅辅助）。";
        }catch(Exception ignored){return "系统网络时钟：暂不可用。";}
    }
    private void cancelClockProbe(){
        PublicClockReader probe=clockProbe;clockProbe=null;clockBaseReceipt="";
        if(probe!=null){try{probe.close();}catch(RuntimeException ignored){}}
        if(liveRefresh!=null&&pendingRecovery==null)liveRefresh.setText("实时行情准入核验（不发布）");
    }
    // This is a separate, one-shot auxiliary diagnostic after an actual future-quote denial.
    // It never invokes the live parser, storage, fund/strategy logic, or changes any clock.
    private void beginClockDiagnostic(int id,int run,String terminal,long anchorWall,long anchorElapsed){
        final long now=SystemClock.elapsedRealtime();
        final ExecutorService pool=executor;
        if(id!=generation||run!=job||pool==null||clockProbe!=null||bracketProbe!=null||pendingRecovery!=null||
            !ready||!riskDraft.isEmpty()||getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
        if(!ClockDiagnosticPolicy.continuous(anchorWall,anchorElapsed,System.currentTimeMillis(),now)){
            status.setText(terminal+"\n独立时钟核验未启动：原采集终点与当前时钟不连续，无法归因。");return;
        }
        if(rateWait(now)>0||ClosedPairPolicy.PUBLIC_QUOTA.remaining(now)>0||!claim(now)){
            status.setText(terminal+"\n独立时钟核验未启动：冷却、限额或其他任务占用；原行情仍阻断。");return;
        }
        final PublicClockReader probe;
        try{probe=new PublicClockReader();}catch(RuntimeException e){
            OWNER.set(false);status.setText(terminal+"\n独立时钟核验不可用；原行情仍阻断。");return;
        }
        clockProbe=probe;clockBaseReceipt=terminal;
        String osNote=networkClockNote();
        enable(false);liveRefresh.setText("取消时钟核验");
        status.setText(terminal+"\n独立时钟核验进行中（最多30秒，不发布）。\n"+osNote);
        try{pool.execute(()->{
            String outcome;
            try{
                ClockDiagnosticPolicy.Clock clock=new ClockDiagnosticPolicy.Clock(){
                    public long elapsed(){return SystemClock.elapsedRealtime();}
                    public void sleep(long ms)throws InterruptedException{Thread.sleep(ms);}
                };
                ClockDiagnosticPolicy.Result result=ClockDiagnosticPolicy.collect(clock,probe::read,
                    ()->clockProbe==probe&&id==generation,
                    ()->rateWait(SystemClock.elapsedRealtime())==0L&&ClosedPairPolicy.PUBLIC_QUOTA.remaining(SystemClock.elapsedRealtime())==0L,
                    now+ClockDiagnosticPolicy.GAP,anchorWall,anchorElapsed);
                outcome=result.receipt();
            }catch(ClosedPairPolicy.Failure e){
                if(e.reason==ClosedPairPolicy.Reason.RATE_LIMIT)pauseAfterRateLimit(SystemClock.elapsedRealtime(),e.cooldownMs);
                outcome="独立时钟核验停止："+e.reason.label+"；原行情仍阻断。";
            }catch(InterruptedException e){
                Thread.currentThread().interrupt();outcome="独立时钟核验已取消；原行情仍阻断。";
            }catch(Exception e){
                outcome="独立时钟核验不可用；原行情仍阻断。";
            }finally{try{probe.close();}catch(RuntimeException ignored){}finally{OWNER.set(false);}}
            final String report=outcome;
            ui.post(()->{
                if(clockProbe!=probe||id!=generation||run!=job||web==null||getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
                clockProbe=null;clockBaseReceipt="";liveRefresh.setText("实时行情准入核验（不发布）");
                enable(ready);status.setText(terminal+"\n"+osNote+"\n"+report);
            });
        });}catch(RuntimeException e){
            cancelClockProbe();OWNER.set(false);enable(ready);status.setText(terminal+"\n独立时钟核验未能启动；原行情仍阻断。");
        }
    }
    private String jsResult(int id,String expression,long until) throws InterruptedException {
        if(id!=generation||SystemClock.elapsedRealtime()>=until)return null;
        CompletableFuture<String> value=new CompletableFuture<>();
        ui.post(()->{
            if(id!=generation||web==null){value.complete(null);return;}
            web.evaluateJavascript(expression,value::complete);
        });
        try{return value.get(Math.min(1000L,Math.max(1L,until-SystemClock.elapsedRealtime())),TimeUnit.MILLISECONDS);}
        catch(java.util.concurrent.TimeoutException|java.util.concurrent.ExecutionException e){return null;}
    }
    // Use the exact bundled independent parser on the already observed
    // initial frames before spending any REST quota. This is an extra deny
    // gate, never authority to publish or to skip the subsequent full replay.
    private String checkInitialFrames(int id,int run,PublicObservationSocket observer,long deadline,
            java.util.concurrent.atomic.AtomicReference<LiveFrameBuffer.Snapshot> deniedPrefix,String referenceEvidence)throws Exception{
        long until=Math.min(deadline,SystemClock.elapsedRealtime()+6000L);
        LiveFrameBuffer.Snapshot prefix=observer.snapshot(observer.currentSession());
        if(prefix==null)return "初始实时会话已失效";
        String encoded=encode(prefix,new JSONObject(),java.util.Collections.emptyList(),observer.isDual());
        int count=(encoded.length()+32767)/32768;
        if(count<1||count>512)return "初始消息证据过大";
        ui.post(()->{
            if(id!=generation||run!=job||web==null)return;
            send("window.beginLivePrefix?.("+run+","+(referenceEvidence==null?"null":JSONObject.quote(referenceEvidence))+")");
            for(int n=0;n<count;n++){
                String chunk=encoded.substring(n*32768,Math.min(encoded.length(),(n+1)*32768));
                send("window.pushLivePrefixChunk?.("+run+","+n+","+count+","+JSONObject.quote(chunk)+")");
            }
            send("window.finishLivePrefix?.("+run+")");
        });
        while(id==generation&&observer.readyForReads()&&SystemClock.elapsedRealtime()<until){
            String raw=jsResult(id,"window.livePrefixReceipt?.("+run+")",until);
            if(raw!=null&&raw.length()<=2048){
                Object v=new JSONTokener(raw).nextValue();
                if(v instanceof String&&((String)v).length()>0&&((String)v).length()<=120){
                    if(SystemClock.elapsedRealtime()>=until||!observer.readyForReads()||id!=generation)break;
                    if(deniedPrefix!=null&&!"继续读取".equals(v)&&!"条件校时继续读取".equals(v))deniedPrefix.set(prefix);
                    return (String)v;
                }
            }
            Thread.sleep(100L);
        }
        String timing=observer.timingFailure();
        return timing==null?"初始消息核验超时或会话失效，未读取行情":timing;
    }
    private String waitPhase(int id,int run,PublicObservationSocket observer,long until,String expected) throws InterruptedException{
        while(id==generation&&observer.currentSession()!=0&&SystemClock.elapsedRealtime()<until){
            String state=jsResult(id,"window.liveHandshakeState?.("+run+")",until);
            if(JSONObject.quote(expected).equals(state))return expected;
            if(JSONObject.quote("failed").equals(state)||JSONObject.quote("done").equals(state))return "blocked";
            Thread.sleep(150);
        }
        return "timeout";
    }
    private static BigDecimal decimal(JSONObject obj,String name)throws org.json.JSONException{
        return new BigDecimal(obj.getString(name));
    }
    /** Private rollback rehearsal, never a real strategy write or user-visible ticket. */
    private String rehearse(int id,int run,long start,PublicObservationSocket observer,JSONObject riskInputs,String first,String selectedRisk){
        try{
            long deadline=start+95000L;
            ui.post(()->{if(id==generation&&web!=null)chunks(run,first,false);});
            String firstState=waitPhase(id,run,observer,Math.min(deadline,SystemClock.elapsedRealtime()+8000),"prepared");
            if(!"prepared".equals(firstState))return "blocked".equals(firstState)?"无候选或已阻断":"核验超时或失败";
            LiveFrameBuffer.Snapshot chosen=observer.snapshot(observer.currentSession());
            if(chosen==null)return "行情或会话已变化";
            String captured=encode(chosen,riskInputs);
            ui.post(()->{if(id==generation&&web!=null)chunks(run,captured,true);});
            String finalState=waitPhase(id,run,observer,Math.min(deadline,SystemClock.elapsedRealtime()+8000),"done");
            if(!"done".equals(finalState))return "核验超时或失败";
            String raw=jsResult(id,"window.takePrivateRehearsal?.("+run+")",deadline);
            if(raw==null)return "核验超时或失败";
            if("null".equals(raw))return "无候选或已阻断";
            if(raw.length()>256000)return "核验超时或失败";
            Object decoded=new JSONTokener(raw).nextValue();
            if(!(decoded instanceof String)||((String)decoded).length()>120000)return "核验超时或失败";
            JSONObject out=new JSONObject((String)decoded),ticket=out.getJSONObject("ticket"),quote=out.getJSONObject("quote");
            long at=out.getLong("at"),marketTime=quote.getLong("time");
            if(!"BTC-USDT".equals(quote.getString("symbol"))||!"BingX WS".equals(ticket.getString("source"))||
                ticket.getLong("market_time")!=marketTime||ticket.getLong("created")!=at||
                decimal(ticket,"price").compareTo(decimal(quote,"price"))!=0)
                return "核验超时或失败";
            JSONObject local=new JSONObject(selectedRisk),claimed=out.getJSONObject("limits");
            BigDecimal capital=decimal(local,"capital");
            BigDecimal budget=decimal(local,"cap").min(capital.multiply(decimal(local,"risk")).divide(new BigDecimal("100")));
            BigDecimal notional=decimal(local,"notional").min(capital.multiply(decimal(local,"leverage")));
            int maxActive=local.getInt("max_active");
            if(budget.compareTo(decimal(claimed,"budget"))!=0||notional.compareTo(decimal(claimed,"notional"))!=0||maxActive!=claimed.getInt("max_active"))
                return "核验超时或失败";
            LocalPublicationGate.Limits limits=new LocalPublicationGate.Limits(budget,notional,maxActive);
            if(id!=generation||!DecisionSessionGuard.current(chosen,observer.snapshot(observer.currentSession()),marketTime,at))
                return "行情或会话已变化";
            LocalStrategyJournal journal=new LocalStrategyJournal(getContext());
            try{
                // The real publish method is never called by this pane.
                String denial=journal.rehearseAfterIndependentValidation(ticket.toString(),limits,at);
                if(id!=generation||!DecisionSessionGuard.current(chosen,observer.snapshot(observer.currentSession()),marketTime,at))
                    return "行情或会话已变化";
                return denial==null?"私有事务回滚演练通过":"私有累计风控拒绝";
            }finally{journal.close();}
        }catch(InterruptedException e){Thread.currentThread().interrupt();return "核验超时或失败";}
        catch(Exception e){return "核验超时或失败";}
    }
    private static long receiptInteger(JSONObject r,String key)throws org.json.JSONException{
        Object v=r.get(key);
        if(!(v instanceof Long||v instanceof Integer))throw new org.json.JSONException("invalid receipt");
        return ((Number)v).longValue();
    }
    private JSONObject rollingRequest(int id,int run,int serial,String mode,String encoded,long until,PublicObservationSocket observer)throws Exception{
        if(id!=generation||!observer.readyForReads()||SystemClock.elapsedRealtime()>=until)
            throw new IllegalStateException("expired rolling request");
        if(!ui.post(()->{
            if(id!=generation||run!=job||web==null||!rollingRunning)return;
            if(encoded==null)send("window.rollingAction?.("+run+","+serial+","+JSONObject.quote(mode)+")");
            else{
                int count=(encoded.length()+32767)/32768;
                if(count<1||count>512)return;
                send("window.beginRollingInput?.("+run+","+serial+","+JSONObject.quote(mode)+")");
                for(int n=0;n<count;n++){
                    String chunk=encoded.substring(n*32768,Math.min(encoded.length(),(n+1)*32768));
                    send("window.pushRollingInput?.("+run+","+serial+","+n+","+count+","+JSONObject.quote(chunk)+")");
                }
                send("window.finishRollingInput?.("+run+","+serial+")");
            }
        }))throw new IllegalStateException("rolling bridge unavailable");
        while(id==generation&&observer.readyForReads()&&SystemClock.elapsedRealtime()<until){
            String raw=jsResult(id,"window.takeRollingReceipt?.("+run+","+serial+")",until);
            if(raw!=null&&!"null".equals(raw)){
                if(raw.length()>("rolling_finalize".equals(mode)?256000:8192))throw new IllegalStateException("rolling receipt size");
                Object value=new JSONTokener(raw).nextValue();
                if(!(value instanceof String))throw new IllegalStateException("rolling receipt type");
                JSONObject receipt=new JSONObject((String)value);
                String stage=switch(mode){
                    case "rolling_start"->"rolling-started";
                    case "rolling_step"->"rolling-batch";
                    case "rolling_prepare"->"rolling-prepared";
                    case "rolling_finalize"->"rolling-finalized";
                    default->throw new IllegalStateException("rolling mode");
                };
                if(receipt.optBoolean("failed")){
                    String reason=receipt.optString("reason","");
                    if(!java.util.Set.of("INITIAL_REST_PACING","INITIAL_REST_CLOCK","INITIAL_STRICT_GATE",
                        "INITIAL_CLOCK","INITIAL_MODE","INITIAL_PROTOCOL","PANE_PROTOCOL").contains(reason))
                        reason="PANE_PROTOCOL";
                    String diagnostic=receipt.optString("diagnostic","");
                    if(!"INITIAL_STRICT_GATE".equals(reason))diagnostic="";
                    else if(!diagnostic.matches("^(?:PACKET|FRAME|PERIODS|ACK|PAIR_(?:1m|5m|15m|30m|1h|4h|1d|1w)_(?:SHAPE|CLOCK|COUNT|ROWS|MISMATCH|BOUNDARY|NUMBER|GAP|OTHER|ACK|ROLLOVER)|RISK_(?:MISSING|CONTRACTS|PREMIUM|FUNDING)|MARKET_(?:COHERENCE|STALE|GAP|RECOVERING|QUOTE_HISTORY|LIMITED|QUOTE_AMBIGUITY|QUOTE_FUTURE|QUOTE_OLD|HEARTBEAT_STALE|OTHER)|INSPECTION(?:_(?:VOLUME|PROFILE|CONTRACTS|PREMIUM|FUNDING|VIEW))?|UNKNOWN)$"))diagnostic="UNKNOWN";
                    android.util.Log.i("BTCObservation","rolling_worker_failure mode="+mode+" serial="+serial+" reason="+reason+
                        (diagnostic.isEmpty()?"":" diagnostic="+diagnostic));
                    if("rolling_start".equals(mode)&&reason.startsWith("INITIAL_"))
                        throw new RollingInitialGateDenied(reason,diagnostic);
                    throw new IllegalStateException("rolling receipt rejected");
                }
                if(receiptInteger(receipt,"id")!=run||
                    receiptInteger(receipt,"serial")!=serial||!stage.equals(receipt.opt("stage"))||
                    !Boolean.FALSE.equals(receipt.opt("publish"))||!(receipt.opt("ready") instanceof Boolean)||
                    id!=generation||!observer.readyForReads()||SystemClock.elapsedRealtime()>until)
                    throw new IllegalStateException("rolling receipt rejected");
                return receipt;
            }
            Thread.sleep(30L);
        }
        if(observer.networkEnded()&&id==generation)throw new RollingWireEnded();
        throw new IllegalStateException("rolling receipt expired");
    }
    private static String encodeRolling(RollingFrameBuffer.Batch b,JSONObject update,boolean dual)throws org.json.JSONException{
        JSONArray frames=new JSONArray(),updates=new JSONArray();
        for(LiveFrameBuffer.Frame f:b.frames)
            frames.put(new JSONObject().put("wall",f.wall).put("elapsed",f.elapsed).put("raw",f.raw));
        if(update!=null)updates.put(update);
        JSONObject packet=new JSONObject().put("session",b.session).put("startWall",b.startWall)
            .put("startElapsed",b.startElapsed).put("wall",b.wall).put("elapsed",b.elapsed)
            .put("first",b.first).put("active",true).put("frames",frames).put("updates",updates);
        if(dual)packet.put("admissionMode",PublicObservationSocket.DUAL_MODE);
        byte[] bytes=packet.toString().getBytes(StandardCharsets.UTF_8);
        if(bytes.length>12*1024*1024)throw new IllegalArgumentException("持续证据过大");
        return Base64.encodeToString(bytes,Base64.NO_WRAP);
    }
    private static final class RollingWireEnded extends Exception {}
    private static final class RollingInitialGateDenied extends Exception {
        final String code;
        RollingInitialGateDenied(String reason,String detail){code=reason+(detail.isEmpty()?"":" / "+detail);}
    }
    private static final class RollingOutcome{
        final String reason;
        final RollingReconnectPolicy.Cause cause;
        RollingOutcome(String reason,RollingReconnectPolicy.Cause cause){this.reason=reason;this.cause=cause;}
        static RollingOutcome terminal(String reason){return new RollingOutcome(reason,RollingReconnectPolicy.Cause.TERMINAL);}
    }
    // The original one-shot private transaction remains unchanged. The rolling
    // path additionally binds its transaction to the exact incremental native
    // batch and current acknowledgement, not merely a previous ready flag.
    private LocalStrategyJournal.Rehearsal rehearseRolling(int id,JSONObject out,String selectedRisk,PublicObservationSocket observer,
            RollingFrameBuffer.Batch batch,RollingFrameBuffer.Receipt ack,long deadline,ClosedPairPolicy.Clock clock)throws Exception{
        if(out.toString().length()>120000||out.length()!=4)throw new IllegalStateException("invalid rolling rollback payload");
        JSONObject ticket=out.getJSONObject("ticket"),quote=out.getJSONObject("quote"),claimed=out.getJSONObject("limits");
        long at=receiptInteger(out,"at"),marketTime=receiptInteger(quote,"time");
        if(!"BTC-USDT".equals(quote.getString("symbol"))||!"BTC-USDT".equals(ticket.getString("symbol"))||
            !"BingX".equals(ticket.getString("exchange"))||!"BingX WS".equals(ticket.getString("source"))||
            receiptInteger(ticket,"market_time")!=marketTime||receiptInteger(ticket,"created")!=at||
            decimal(ticket,"price").compareTo(decimal(quote,"price"))!=0)
            throw new IllegalStateException("rolling ticket evidence mismatch");
        JSONObject local=new JSONObject(selectedRisk);
        BigDecimal capital=decimal(local,"capital");
        BigDecimal budget=decimal(local,"cap").min(capital.multiply(decimal(local,"risk")).divide(new BigDecimal("100")));
        BigDecimal notional=decimal(local,"notional").min(capital.multiply(decimal(local,"leverage")));
        int maxActive=local.getInt("max_active");
        if(budget.compareTo(decimal(claimed,"budget"))!=0||notional.compareTo(decimal(claimed,"notional"))!=0||
            maxActive!=receiptInteger(claimed,"max_active"))throw new IllegalStateException("rolling risk mismatch");
        java.util.function.BooleanSupplier fresh=()->id==generation&&
            RollingDecisionGuard.current(batch,clock.wall(),clock.elapsed(),at,marketTime,deadline)&&
            observer.currentRollingAcknowledgement(ack,batch.session);
        if(!fresh.getAsBoolean())return LocalStrategyJournal.Rehearsal.STALE;
        LocalPublicationGate.Limits limits=new LocalPublicationGate.Limits(budget,notional,maxActive);
        LocalStrategyJournal journal=new LocalStrategyJournal(getContext());
        final LocalStrategyJournal.Rehearsal result;
        try{
            result=journal.rehearseCurrent(ticket.toString(),limits,at,fresh);
        }finally{journal.close();}
        return fresh.getAsBoolean()?result:LocalStrategyJournal.Rehearsal.STALE;
    }
    private static JSONObject checkedAnalysis(JSONObject view,RollingFrameBuffer.Batch batch,long now)throws Exception{
        if(view.length()!=5||view.toString().length()>2048)throw new IllegalStateException("analysis receipt size");
        long at=receiptInteger(view,"at"),asOf=receiptInteger(view,"as_of");
        if(at<batch.wall||at>now||now-at>2000L||asOf>at||at-asOf>8000L||
            Math.floorDiv(at,60000L)!=Math.floorDiv(batch.wall,60000L))
            throw new IllegalStateException("analysis receipt time");
        String reason=view.getString("reason");
        if(!java.util.Arrays.asList("关键周期冲突","行情或结构变化","无合格候选或风控拒绝","独立风控验证未通过",
            "候选通过独立校验，尚未发布","1m 极端波动","5m 极端波动","15m 极端波动","30m 极端波动",
            "1h 极端波动","4h 极端波动","1d 极端波动","1w 极端波动").contains(reason))
            throw new IllegalStateException("analysis receipt reason");
        JSONArray periods=view.getJSONArray("periods"),families=view.getJSONArray("families");
        if(periods.length()!=8||families.length()!=6)throw new IllegalStateException("analysis receipt coverage");
        for(int n=0;n<8;n++)if(!(periods.get(n) instanceof Integer)||periods.getInt(n)<-1||periods.getInt(n)>1)
            throw new IllegalStateException("analysis trend");
        for(int n=0;n<6;n++)if(!(families.get(n) instanceof Integer)||families.getInt(n)<0||families.getInt(n)>2)
            throw new IllegalStateException("analysis family");
        return view;
    }
    private RollingOutcome continueRolling(int id,int run,ClosedPairPolicy.Clock clock,long start,PublicObservationSocket observer,
            LiveFrameBuffer.Snapshot snapshot,String initialEncoded,java.util.List<RestClockLedger.Entry> initial,String selectedRisk,
            java.util.List<RollingVolumeFence.Incident> incidents,RollingRequestPacer requestPacer)throws Exception{
        long until=Math.min(start+ClosedPairPolicy.LIVE_BUDGET_MS,snapshot.elapsed+15000L);
        JSONObject first=rollingRequest(id,run,1,"rolling_start",initialEncoded,until,observer);
        if(!Boolean.TRUE.equals(first.opt("accepted"))||!Boolean.FALSE.equals(first.opt("ready"))||
            receiptInteger(first,"next_frame")!=snapshot.frames.size()||
            !observer.continueAfterVerifiedInitial(snapshot,start+ClosedPairPolicy.LIVE_BUDGET_MS))
            return RollingOutcome.terminal("原95秒首次核验或原生前缀交接未通过");
        if(id!=generation||!observer.readyForReads()||!completeVolumeRecovery(getContext(),incidents,first))
            return RollingOutcome.terminal("异常周期独立收盘复核未完成；实时仍阻断");
        if(!incidents.isEmpty())ui.post(()->{
            if(id==generation&&run==job&&rollingRunning)
                status.setText("异常会话已隔离；新会话八周期双读、受影响历史纳入或排除核验完成，等待当前实时检查。");
        });
        final long session=snapshot.session;
        if(!observer.onRollingInvalidated(()->{
            final long ended=SystemClock.elapsedRealtime();
            ui.post(()->{
                if(id!=generation||run!=job||!rollingRunning||web==null)return;
                if(observer.networkEnded()&&rollingOutageStart<0L)rollingOutageStart=ended;
                send("window.clearRollingAnalysis?.("+run+")");
                status.setText("实时会话已失效；所有当前分析已撤销，不发布策略单。");
            });
        }))return new RollingOutcome("实时会话在独立核验交接时已失效",observer.networkEnded()?
            RollingReconnectPolicy.Cause.WIRE_ENDED:RollingReconnectPolicy.Cause.TERMINAL);
        java.util.function.BooleanSupplier active=()->id==generation&&observer.currentSession()==session&&observer.readyForReads();
        RollingPublicReader reader=new RollingPublicReader(clock,snapshot.startWall,snapshot.startElapsed,initial,active,requestPacer);
        ExecutorService restPool=Executors.newSingleThreadExecutor();
        try{
            RollingForegroundController<JSONObject> controller=new RollingForegroundController<>(new RollingForegroundController.Port<>(){
                int serial=1,stepSerial;
                long stepWorkerWall,stepReceiptMs;
                boolean stepRefresh;
                String stepDiagnostic;
                JSONObject decisionView;
                public boolean active(){return active.getAsBoolean();}
                public long wall(){return clock.wall();}
                public long elapsed(){return clock.elapsed();}
                public void sleep(long ms)throws InterruptedException{clock.sleep(ms);}
                public RollingFrameBuffer.Batch checkpoint(){return observer.rollingCheckpoint(session);}
                public RollingFrameBuffer.Receipt acknowledge(RollingFrameBuffer.Batch batch,long next){return observer.acknowledgeRolling(batch,next);}
                public boolean current(RollingFrameBuffer.Receipt receipt){return active()&&observer.currentRollingAcknowledgement(receipt,session);}
                public RollingForegroundController.Step step(RollingFrameBuffer.Batch batch,JSONObject update,long deadline)throws Exception{
                    JSONObject r=rollingRequest(id,run,++serial,"rolling_step",encodeRolling(batch,update,observer.isDual()),deadline,observer);
                    if(!Boolean.TRUE.equals(r.opt("accepted")))throw new IllegalStateException("rolling step denied");
                    String diagnostic=r.getString("diagnostic");
                    long observedWall=receiptInteger(r,"observed_wall");
                    if(!diagnostic.matches("^(?:READY|MARKET_(?:QUOTE_AMBIGUITY|COHERENCE|STALE|GAP|RECOVERING|QUOTE_HISTORY|LIMITED|OTHER|HEARTBEAT_STALE|QUOTE_FUTURE|QUOTE_OLD)|RISK_(?:SESSION|STALE|ROLLOVER|MARKET|PROFILE|OTHER))$")||
                       ("READY".equals(diagnostic)!=Boolean.TRUE.equals(r.opt("ready")))||
                       observedWall<batch.wall||observedWall-batch.wall>RollingFrameBuffer.HANDOFF_MS)
                        throw new IllegalStateException("rolling step diagnostic contract");
                    // Save primitive counters only; log after the strict
                    // acknowledgement/decision, never in the critical gap.
                    stepSerial=serial;stepWorkerWall=observedWall;stepReceiptMs=clock.elapsed()-batch.elapsed;
                    stepRefresh=update!=null;stepDiagnostic=diagnostic;
                    JSONArray required=r.getJSONArray("needs");
                    if(required.length()>11)throw new IllegalStateException("rolling read requirements");
                    java.util.ArrayList<String> needs=new java.util.ArrayList<>();
                    for(int i=0;i<required.length();i++){
                        Object value=required.get(i);
                        if(!(value instanceof String)||!ROLLING_NEEDS.contains(value)||needs.contains(value))
                            throw new IllegalStateException("rolling read requirement");
                        needs.add((String)value);
                    }
                    return new RollingForegroundController.Step(receiptInteger(r,"next_frame"),Boolean.TRUE.equals(r.opt("ready")),needs);
                }
                public boolean prepare(long deadline)throws Exception{
                    JSONObject r=rollingRequest(id,run,++serial,"rolling_prepare",null,deadline,observer);
                    if(!Boolean.FALSE.equals(r.opt("ready"))||!(r.opt("prepared") instanceof Boolean))throw new IllegalStateException("rolling prepare");
                    return Boolean.TRUE.equals(r.opt("prepared"));
                }
                public RollingForegroundController.Decision finalizeDecision(RollingFrameBuffer.Batch batch,RollingFrameBuffer.Receipt ack,long deadline)throws Exception{
                    JSONObject r=rollingRequest(id,run,++serial,"rolling_finalize",null,deadline,observer);
                    if(!Boolean.FALSE.equals(r.opt("ready"))||!(r.opt("independent_candidate") instanceof Boolean)||
                        !(r.opt("decision_completed") instanceof Boolean))throw new IllegalStateException("rolling finalize");
                    boolean complete=Boolean.TRUE.equals(r.opt("decision_completed"));
                    decisionView=null;
                    if(r.has("analysis")){
                        if(!complete)throw new IllegalStateException("analysis without completed decision");
                        decisionView=checkedAnalysis(r.getJSONObject("analysis"),batch,clock.wall());
                    }
                    if(!Boolean.TRUE.equals(r.opt("independent_candidate"))){
                        if(r.has("rehearsal"))throw new IllegalStateException("unexpected private payload");
                        return complete?RollingForegroundController.Decision.WITHHELD:RollingForegroundController.Decision.INCOMPLETE;
                    }
                    if(!complete)throw new IllegalStateException("incomplete candidate");
                    LocalStrategyJournal.Rehearsal result=rehearseRolling(id,r.getJSONObject("rehearsal"),
                        selectedRisk,observer,batch,ack,deadline,clock);
                    if(result==LocalStrategyJournal.Rehearsal.STALE){
                        decisionView=null;
                        return RollingForegroundController.Decision.INCOMPLETE;
                    }
                    if(result==LocalStrategyJournal.Rehearsal.DENIED){
                        if(decisionView!=null)decisionView.put("reason","无合格候选或风控拒绝");
                        return RollingForegroundController.Decision.WITHHELD;
                    }
                    return RollingForegroundController.Decision.CANDIDATE;
                }
                public void completed(RollingForegroundController.Decision decision,RollingFrameBuffer.Batch batch,
                        RollingFrameBuffer.Receipt ack,long deadline){
                    final JSONObject view=decisionView;decisionView=null;
                    final long minute=Math.floorDiv(batch.wall,60000L);
                    final long finished=clock.elapsed();
                    ui.post(()->{
                        if(id!=generation||run!=job||!rollingRunning||web==null)return;
                        // The original controller already checked the exact native acknowledgement
                        // after finalization. This display is a frozen closed-bar explanation,
                        // not a current quote or executable ticket.
                        if(rollingOutageStart>=0L){
                            long gap=Math.max(0L,finished-rollingOutageStart);
                            long missed=rollingLastDecisionMinute==Long.MIN_VALUE?0L:
                                Math.max(0L,minute-rollingLastDecisionMinute-1L);
                            rollingRecoveryNote=" · 已重新独立准入，中断 "+(gap/1000L)+" 秒，两次决策间未复核 "+missed+" 个完整分钟";
                            rollingOutageStart=-1L;
                        }
                        rollingLastDecisionMinute=minute;
                        if(getWindowVisibility()!=VISIBLE||!observer.readyForReads()||
                           observer.currentSession()!=session||clock.elapsed()>deadline||
                           Math.floorDiv(clock.wall(),60000L)!=minute)return;
                        if(view!=null)send("window.rollingAnalysis?.("+run+","+view.toString()+")");
                    });
                }
                public java.util.concurrent.Future<JSONObject> refresh(String key){
                    return restPool.submit(()->{
                        try{return reader.refresh(key);}
                        catch(ClosedPairPolicy.Failure failure){
                            if(failure.reason==ClosedPairPolicy.Reason.RATE_LIMIT)pauseAfterRateLimit(clock.elapsed(),failure.cooldownMs);
                            throw failure;
                        }
                    });
                }
                public void trace(RollingFrameBuffer.Batch batch,RollingForegroundController.Step step,
                        RollingFrameBuffer.Receipt ack,boolean current,boolean pending,boolean prepared,String action,String state){
                    android.util.Log.i("BTCObservation","rolling_tick serial="+stepSerial+" next="+step.next+" wall="+batch.wall+
                        " worker_wall="+stepWorkerWall+" mono="+batch.elapsed+" receipt_ms="+stepReceiptMs+
                        " frames="+batch.frames.size()+" refresh="+stepRefresh+" gate="+stepDiagnostic+
                        " worker_ready="+step.ready+" caught_up="+ack.caughtUp+
                        " current="+current+" needs="+step.needs.size()+" pending="+pending+" prepared="+prepared+
                        " action="+action+" state="+state);
                }
                public void display(String state){
                    ui.post(()->{
                        if(id!=generation||run!=job||!rollingRunning||web==null)return;
                        if(!observer.readyForReads()){
                            send("window.clearRollingAnalysis?.("+run+")");return;
                        }
                        send("window.rollingDisplay?.("+run+","+JSONObject.quote(state)+")");
                        status.setText("持续实时独立分析（不发布策略单） · "+switch(state){
                            case "admitted"->"最近一次行情核验通过";
                            case "observed"->"最近一次独立决策核验结束";
                            case "incomplete"->"两阶段证据不足或核验未完成";
                            case "candidate"->"候选已完成独立校验与本地事务回滚";
                            default->"等待当前行情/风险证据";
                        }+rollingRecoveryNote);
                    });
                }
            });
            controller.run();
            return new RollingOutcome("连接中断或前台会话已停止",observer.networkEnded()
                ?RollingReconnectPolicy.Cause.WIRE_ENDED:RollingReconnectPolicy.Cause.TERMINAL);
        }catch(java.util.concurrent.ExecutionException e){
            if(e.getCause() instanceof ClosedPairPolicy.Failure failure)return new RollingOutcome(failure.reason.label,
                RollingReconnectPolicy.cause(failure.reason,observer.networkEnded()));
            return RollingOutcome.terminal("持续独立读取失败");
        }catch(RollingWireEnded e){
            return new RollingOutcome("连接中断或前台会话已停止",RollingReconnectPolicy.Cause.WIRE_ENDED);
        }catch(IllegalStateException e){
            return RollingOutcome.terminal("当前回执或独立策略核验未通过");
        }
        finally{
            // No other task may obtain the process owner while an old HTTP
            // request is still executing. Interrupt, then join the sole reader.
            observer.close();
            ui.post(()->{
                if(id!=generation||run!=job||web==null||!rollingRunning)return;
                send("window.endRollingRun?.("+run+")");
                status.setText("持续会话已停止，实时结果全部失效；正在安全结束读取任务。");
            });
            restPool.shutdownNow();
            boolean interrupted=false;
            while(!restPool.isTerminated()){
                try{restPool.awaitTermination(1L,TimeUnit.SECONDS);}
                catch(InterruptedException e){interrupted=true;}
            }
            if(interrupted)Thread.currentThread().interrupt();
        }
    }
    private void cancelPendingRollingRecovery(){
        pendingSourceRecovery=null;
        if(pendingRollingRecovery!=null){pendingRollingRecovery.cancel();pendingRollingRecovery=null;}
    }
    private boolean armRollingRecovery(int id,int run,String selectedRisk,String reason,
                                       RollingReconnectPolicy.Cause cause,long expectedStart){
        long now=SystemClock.elapsedRealtime();
        if(!rollingRunning||id!=generation||run!=job||!ready||web==null||getWindowVisibility()!=VISIBLE||
            !isAttachedToWindow()||!selectedRisk.equals(riskDraft)||riskDraft.isEmpty()||lastAcquisitionStart()!=expectedStart)return false;
        RollingReconnectPolicy.Plan plan=RollingReconnectPolicy.plan(cause,rollingRetries,now,rateWait(now),
            Math.max(volumeWait(System.currentTimeMillis(),now),Math.max(rollingWait(now),ClosedPairPolicy.PUBLIC_QUOTA.remaining(now))));
        if(plan==null)return false;
        pendingRollingRecovery=plan;enable(false);
        status.setText("实时结果已失效；"+reason+"。等待安全冷却后重新独立核验（"+plan.attempt+"/3），可停止，不发布策略。");
        ui.postDelayed(()->{
            if(pendingRollingRecovery!=plan)return;
            long at=SystemClock.elapsedRealtime();
            boolean active=rollingRunning&&id==generation&&run==job&&ready&&web!=null&&getWindowVisibility()==VISIBLE&&
                isAttachedToWindow()&&selectedRisk.equals(riskDraft)&&!riskDraft.isEmpty()&&lastAcquisitionStart()==expectedStart;
            boolean retry=plan.take(at,active&&volumeReady(System.currentTimeMillis()),rateWait(at),Math.max(rollingWait(at),ClosedPairPolicy.PUBLIC_QUOTA.remaining(at)));
            cancelPendingRollingRecovery();rollingRunning=false;enable(ready);
            if(!retry){if(active)status.setText("自动重新核验未启动；冷却、限额或等待状态不满足，不发布策略。");return;}
            rollingRetries=plan.attempt;
            // Normal initial flow: new socket/Worker/REST evidence; no carried
            // market data, candidate, rollback result or receipt.
            poll(true,null,false,true);
        },Math.max(0L,plan.notBefore-now));
        return true;
    }
    private void armRecovery(int id,int run,LiveRecoveryWindow plan,long expectedStart){
        pendingRecovery=plan;
        enable(false);liveRefresh.setText("取消自动复核");liveRefresh.setEnabled(true);
        long delay=Math.max(0L,plan.notBefore-SystemClock.elapsedRealtime());
        ui.postDelayed(()->{
            if(pendingRecovery!=plan)return;
            long now=SystemClock.elapsedRealtime();
            boolean active=id==generation&&run==job&&ready&&web!=null&&getWindowVisibility()==VISIBLE&&isAttachedToWindow()&&riskDraft.isEmpty();
            boolean retry=plan.take(now,active&&lastAcquisitionStart()==expectedStart&&(!plan.historicalOnly()||plan.historyWallAllowed(System.currentTimeMillis())),rateWait(now),ClosedPairPolicy.PUBLIC_QUOTA.remaining(now));
            cancelPendingRecovery();
            if(!active)return;
            if(!retry){
                enable(ready);status.setText("自动复核未启动：冷却、限额或等待状态不满足；未发请求。上次："+plan.firstFailure+"；不发布策略。"+plan.firstDiagnostic());return;
            }
            // Normal claim, window, ACK/prefix and original full validation.
            // No carried socket, pages, metadata, quote or risk profile.
            enable(ready); // if the normal claim refuses, leave controls usable
            poll(!plan.historicalOnly(),plan);
        },delay);
    }
    // Constructor accessible only to the actual original pane, after claim().
    // Native receiver/worker use volatile generation and identity, not UI reads.
    static final class NtsForegroundLease implements NtsForegroundRolling.Display {
        private final ClosedAnalysisPane pane;
        final int generation,job;
        final String risk;
        private final AtomicBoolean revoked=new AtomicBoolean(false);
        volatile NtsStreamingProvider source;
        volatile PublicObservationSocket socket;
        volatile NtsProductWorkerChannelResearch worker;
        volatile boolean displayCleared=true;
        private volatile boolean rollingCleanup=true;
        volatile boolean sourceJoined,socketJoined,workerJoined;
        volatile int initialReads,completedCount;
        volatile long firstCurrentElapsed=-1L,lastCompletedMinute=Long.MIN_VALUE;
        void initialConfirmed(int reads){if(active()&&reads==19)initialReads=reads;}
        void firstCurrent(long e){if(active()&&firstCurrentElapsed<0L)firstCurrentElapsed=e;}
        void completed(long minute){if(active()&&minute>lastCompletedMinute){lastCompletedMinute=minute;completedCount++;}}
        private NtsForegroundLease(ClosedAnalysisPane p,int g,int j,String r){pane=p;generation=g;job=j;risk=r;}
        boolean active(){
            return !revoked.get()&&OWNER.get()&&pane.foregroundLease==this&&pane.generation==generation;
        }
        synchronized void rememberSource(NtsStreamingProvider s){
            if(source!=null||s==null)throw new IllegalStateException("source identity");
            source=s;if(!active()){s.close();throw new IllegalStateException("owner revoked");}
        }
        synchronized void rememberWorker(NtsProductWorkerChannelResearch w){
            if(worker!=null||w==null)throw new IllegalStateException("worker identity");
            worker=w;if(!active()){w.close();throw new IllegalStateException("owner revoked");}
        }
        synchronized void rememberSocket(PublicObservationSocket s){
            if(socket!=null||s==null)throw new IllegalStateException("socket identity");
            socket=s;
            s.setVolumeStopListener(regression->rememberVolumeIncident(pane.getContext(),regression));
            pane.liveSocket=s;
            if(!active()){s.close();throw new IllegalStateException("owner revoked");}
        }
        boolean marketPermit(){
            long e=SystemClock.elapsedRealtime();
            return active()&&rateWait(e)==0L&&rollingWait(e)==0L&&ClosedPairPolicy.PUBLIC_QUOTA.remaining(e)==0L&&
                volumeReady(System.currentTimeMillis())&&volumeSnapshot().isEmpty();
        }
        boolean markAcquisition(){if(!marketPermit())return false;markAcquisitionStart(SystemClock.elapsedRealtime());return active();}
        public void rateLimit(long now,long delay){pane.pauseAfterRateLimit(now,delay);}
        public void status(String fixed){pane.ui.post(()->{if(active())pane.status.setText(fixed);});}
        public void frozen(String text,java.util.function.BooleanSupplier fresh){
            if(text==null||text.length()>2048||fresh==null)return;
            pane.ui.post(()->{
                if(active()&&fresh.getAsBoolean()&&pane.job==job&&pane.riskDraft.equals(risk)&&
                    pane.getWindowVisibility()==VISIBLE&&pane.isAttachedToWindow()){
                    displayCleared=false;pane.frozenView.setText(text);pane.frozenView.setVisibility(VISIBLE);
                }
            });
        }
        void rollingEntered(){rollingCleanup=false;}
        void rollingJoined(){rollingCleanup=true;}
        void cancel(){
            revoked.set(true);
            NtsProductWorkerChannelResearch w=worker;if(w!=null)try{w.close();}catch(RuntimeException ignored){}
            PublicObservationSocket s=socket;if(s!=null)try{s.close();}catch(RuntimeException ignored){}
            NtsStreamingProvider p=source;if(p!=null)try{p.close();}catch(RuntimeException ignored){}
        }
        boolean closeAndJoin(){
            cancel();
            try{workerJoined=worker==null||worker.closeAndAwait(SystemClock.elapsedRealtime()+5000L);}catch(RuntimeException unavailable){workerJoined=false;}
            try{socketJoined=socket==null||socket.closeAndAwait(SystemClock.elapsedRealtime()+5000L);}catch(RuntimeException unavailable){socketJoined=false;}
            try{sourceJoined=source==null||source.closeAndJoin();}catch(RuntimeException unavailable){sourceJoined=false;}
            if(socket!=null&&socket.volumeRegressionReceipt()!=null)rememberVolumeIncident(pane.getContext(),socket.volumeRegressionReceipt());
            if(!displayCleared){
                CompletableFuture<Boolean> cleared=new CompletableFuture<>();
                pane.ui.post(()->{
                    if(pane.foregroundLease!=this){cleared.complete(false);return;}
                    pane.frozenView.setText("");pane.frozenView.setVisibility(GONE);displayCleared=true;cleared.complete(true);
                });
                try{cleared.get(5000L,TimeUnit.MILLISECONDS);}catch(Exception unavailable){/* no owner release without barrier */}
            }
            return workerJoined&&socketJoined&&sourceJoined&&rollingCleanup&&displayCleared;
        }
    }
    private void startNtsForeground(ExecutorService pool,int id,int run,String risk){
        NtsForegroundLease lease=new NtsForegroundLease(this,id,run,risk);
        foregroundLease=lease;
        status.setText("正在启动独立授时与私有本地分析；未发布策略。");
        try{
            pool.execute(()->{
                NtsForegroundSession.Result result;
                try{result=NtsForegroundSession.run(getContext(),lease);}
                catch(RuntimeException unavailable){lease.cancel();result=new NtsForegroundSession.Result(NtsForegroundRolling.End.TERMINAL,false,"");}
                final NtsForegroundSession.Result ended=result;
                markRollingEnd(SystemClock.elapsedRealtime());
                long expectedStart=lastAcquisitionStart();
                if(result.cleaned){
                    foregroundLease=null;liveSocket=null;OWNER.set(false);
                }
                ui.post(()->{
                    if(id!=generation||run!=job||web==null)return;
                    if(!ended.cleaned){
                        rollingRunning=false;enable(ready);
                        status.setText("旧会话清理未确认，已阻断所有新读取；请重新启动应用。不发布策略。");return;
                    }
                    if(ended.end==NtsForegroundRolling.End.WIRE_ENDED&&armRollingRecovery(id,run,risk,"实际行情连接结束",RollingReconnectPolicy.Cause.WIRE_ENDED,expectedStart))return;
                    if(ended.end==NtsForegroundRolling.End.FIXED_ESCAPE&&armSourceRecovery(id,run,risk,ended.network,expectedStart,lease))return;
                    rollingRunning=false;enable(ready);
                    status.setText("双通道会话已结束；旧分析已撤销，不发布策略。");
                });
            });
        }catch(RuntimeException refused){
            lease.cancel();foregroundLease=null;OWNER.set(false);rollingRunning=false;enable(ready);
            status.setText("本地读取任务未能启动；不发布策略。");
        }
    }
    private boolean armSourceRecovery(int id,int run,String risk,String network,long expectedStart,NtsForegroundLease old){
        long now=SystemClock.elapsedRealtime();
        if(!rollingRunning||id!=generation||run!=job||!ready||web==null||getWindowVisibility()!=VISIBLE||
            !isAttachedToWindow()||!risk.equals(riskDraft)||risk.isEmpty()||lastAcquisitionStart()!=expectedStart||
            foregroundLease!=null||OWNER.get()||network.isEmpty()||!network.equals(NtsForegroundSession.validatedNetwork(getContext())))return false;
        long wait=Math.max(volumeWait(System.currentTimeMillis(),now),Math.max(rollingWait(now),ClosedPairPolicy.PUBLIC_QUOTA.remaining(now)));
        NtsSourceTurnoverPolicy.Plan plan=NtsSourceTurnoverPolicy.plan(NtsSourceTurnoverPolicy.Kind.ACTUAL_FIXED_ESCAPE,
            sourceRenewals,now,rateWait(now),wait,old.sourceJoined,old.rollingCleanup&&old.socketJoined,
            old.workerJoined,old.displayCleared,!OWNER.get(),network.equals(NtsForegroundSession.validatedNetwork(getContext())));
        if(plan==null)return false;
        pendingSourceRecovery=plan;enable(false);
        status.setText("独立授时区间失效；旧会话已撤销。等待原安全冷却后更换授时，可停止。不发布策略。");
        ui.postDelayed(()->{
            if(pendingSourceRecovery!=plan)return;
            long e=SystemClock.elapsedRealtime();
            boolean active=rollingRunning&&id==generation&&run==job&&ready&&web!=null&&
                getWindowVisibility()==VISIBLE&&isAttachedToWindow()&&risk.equals(riskDraft)&&!risk.isEmpty()&&
                lastAcquisitionStart()==expectedStart&&foregroundLease==null&&!OWNER.get()&&
                network.equals(NtsForegroundSession.validatedNetwork(getContext()))&&volumeReady(System.currentTimeMillis())&&volumeSnapshot().isEmpty();
            long q=Math.max(rollingWait(e),ClosedPairPolicy.PUBLIC_QUOTA.remaining(e));
            boolean take=plan.take(e,active,rateWait(e),q);pendingSourceRecovery=null;rollingRunning=false;enable(ready);
            if(!take){if(active)status.setText("独立授时重新核验未启动；不发布策略。");return;}
            sourceRenewals++;poll(true,null,false,true);
        },Math.max(0L,plan.notBefore-now));
        return true;
    }
    private void poll(boolean live){poll(live,null);}
    private void poll(boolean live,LiveRecoveryWindow previous){poll(live,previous,false);}
    private void poll(boolean live,LiveRecoveryWindow previous,boolean bracketMode){poll(live,previous,bracketMode,false);}
    private void poll(boolean live,LiveRecoveryWindow previous,boolean bracketMode,boolean rollingMode){
        final ExecutorService pool=executor;
        final boolean dualMode=rollingMode&&rollingDual;
        if(bracketMode&&(!live||previous!=null||!riskDraft.isEmpty()))return;
        if(rollingMode&&(!live||previous!=null||bracketMode||riskDraft.isEmpty()||rollingRunning))return;
        if(rollingMode&&!volumeReady(System.currentTimeMillis())){
            status.setText("已隔离成交量异常；"+volumeWaitText()+"不发布策略。");return;
        }
        if(dualMode&&!volumeSnapshot().isEmpty()){
            status.setText("原九频道异常隔离记录尚未独立清除；须先完成九频道恢复核验。双通道不清除旧记录，不发布策略。");return;
        }
        final long clickedAt=SystemClock.elapsedRealtime();
        if(!ready||pool==null||pendingRecovery!=null||clockProbe!=null||bracketProbe!=null||getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
        long quotaWait=ClosedPairPolicy.PUBLIC_QUOTA.remaining(clickedAt);
        if(quotaWait>0){
            status.setText("行情额度冷却中，至少再等待 "+(quotaWait/1000L+(quotaWait%1000L==0?0:1))+" 秒；未发请求。"+(previous!=null?" 上次："+previous.firstFailure+previous.firstDiagnostic():""));return;
        }
        if(!claim(clickedAt)){
            long wait=rateWait(clickedAt),rollingQuiet=rollingWait(clickedAt);
            status.setText((wait>0?"行情接口限流冷却中，至少再等待 "+(wait/1000L+(wait%1000L==0?0:1))+" 秒；未发请求。":rollingQuiet>0?"持续读取结束后的安全额度冷却中；至少再等待 "+((rollingQuiet+999)/1000)+" 秒。":"已有读取任务或尚未达到60秒间隔。")+(previous!=null?" 上次："+previous.firstFailure+previous.firstDiagnostic():""));
            return;
        }
        final int id=generation, run=++job;
        final java.util.List<RollingVolumeFence.Incident> rollingIncidents=rollingMode?volumeSnapshot():java.util.Collections.emptyList();
        final String selectedRisk=riskDraft;
        final boolean independentHistory=!live;
        final boolean historicalRecovery=previous!=null&&previous.historicalOnly()&&independentHistory;
        final boolean hold=live&&!rollingMode&&!selectedRisk.isEmpty();
        final PublicClockReader bracketReader;
        if(bracketMode){
            try{bracketReader=new PublicClockReader();}
            catch(RuntimeException e){OWNER.set(false);enable(ready);status.setText("完整时钟证据核验无法启动。");return;}
            bracketProbe=bracketReader;
        }else bracketReader=null;
        if(rollingMode)rollingRunning=true;
        enable(false);
        if(dualMode){
            // Normal explicit dual path only, after all original claim gates.
            send("window.cancelClosedFeed?.()");
            startNtsForeground(pool,id,run,selectedRisk);
            return;
        }
        long waiting=ClosedPairPolicy.liveWindowDelay(System.currentTimeMillis());
        status.setText(bracketMode?"完整时钟证据核验：等待安全收盘窗口，尚未发送请求。":live?(waiting>0?"等待下一轮5分钟收盘边界，约 "+((waiting+999)/1000)+" 秒后自动核验；期间不请求行情。":(dualMode?"正在连接独立逐笔成交通道，随后严格核对八周期收盘。":"正在连接策略行情九频道，随后核对八周期。")):"独立历史核验：等待安全收盘窗口；仅REST八周期双读，不连接实时行情。");
        if(independentHistory&&!historicalRecovery)send("window.beginIndependentHistory?.("+run+")");
        else send("window.beginClosedFeed?.("+run+")");
        if(live)send("window.beginLiveEvidence?.("+run+","+JSONObject.quote(selectedRisk)+","+hold+","+bracketMode+","+rollingMode+")");
        if(historicalRecovery)send("window.markClosedRecovery?.("+run+")");
        try{
            pool.execute(()->{
                boolean complete=false;
                PublicObservationSocket observer=null;
                String livePacket=null;
                long captureWall=-1,captureElapsed=-1;
                long captureStartWall=-1,captureStartElapsed=-1;
                java.util.ArrayList<RestClockLedger.Entry> restTimingEntries=new java.util.ArrayList<>();
                String rehearsalState=null;
                RollingReconnectPolicy.Cause rollingCause=RollingReconnectPolicy.Cause.TERMINAL;
                String liveReason="实时连接或证据未就绪";
                String stage="初始前检（未读 REST）";
                ClosedPairPolicy sampler=null;
                boolean volumeCause=false;
                ClosedPairPolicy.Reason publicRiskFailure=null;
                JSONObject riskInputs=new JSONObject();
                long recoveryStartWall=0L;
                CaptureBracketSession bracket=null;
                String bracketText="完整时钟证据未完成；原行情准入不变。";
                long bracketSession=0L;
                JSONObject networkBefore=null;
                try {
                    ClosedPairPolicy.Clock clock=new ClosedPairPolicy.Clock(){
                        public long wall(){return System.currentTimeMillis();}
                        public long elapsed(){return SystemClock.elapsedRealtime();}
                        public void sleep(long duration) throws InterruptedException {Thread.sleep(duration);}
                    };
                    if(bracketMode){
                        CaptureBracketSession.Clock bracketClock=new CaptureBracketSession.Clock(){
                            public long wall(){return clock.wall();}
                            public long elapsed(){return clock.elapsed();}
                            public void sleep(long ms)throws InterruptedException{clock.sleep(ms);}
                        };
                        java.util.function.BooleanSupplier active=()->id==generation&&bracketProbe==bracketReader;
                        java.util.function.BooleanSupplier quota=()->rateWait(clock.elapsed())==0L&&ClosedPairPolicy.PUBLIC_QUOTA.remaining(clock.elapsed())==0L;
                        if(!BracketWindowPolicy.await(bracketClock,active,quota)){
                            bracketText="完整时钟证据核验：安全窗口等待取消、限额或时间异常。";return;
                        }
                        bracket=new CaptureBracketSession(bracketClock,deadline->{
                            try{return bracketReader.read(deadline);}
                            catch(ClosedPairPolicy.Failure failure){
                                if(failure.reason==ClosedPairPolicy.Reason.RATE_LIMIT)pauseAfterRateLimit(clock.elapsed(),failure.cooldownMs);
                                throw failure;
                            }
                        },active,quota);
                        ui.post(()->{if(active.getAsBoolean())status.setText("正在读取本轮前置时钟证据（最多5次，不发布）。");});
                        if(!bracket.prepare()||!bracket.awaitCaptureStart()||ClosedPairPolicy.liveWindowDelay(clock.wall())!=0L){
                            bracketText="完整时钟证据核验：前置阶段未通过或已错过安全窗口；"+bracket.reason();return;
                        }
                        networkBefore=ClockReferenceEvidence.networkClock();
                    }else if(!ClosedPairPolicy.awaitLiveWindow(clock,()->id==generation)){
                        liveReason="等待收盘边界时任务取消或时钟异常";return;
                    }
                    final long start=clock.elapsed();
                    if(rollingMode&&!volumeReady(clock.wall())){
                        liveReason="异常K线安全冷却尚未完成；"+volumeWaitText();return;
                    }
                    if(independentHistory){
                        recoveryStartWall=clock.wall();
                        if(historicalRecovery&&(!selectedRisk.isEmpty()||!previous.historyWallAllowed(recoveryStartWall)))return;
                        markAcquisitionStart(start);
                    }
                    if(live){
                        markAcquisitionStart(start);
                        ui.post(()->{if(id==generation)status.setText(dualMode?"正在连接独立逐笔成交通道，随后严格核对八周期收盘。":"正在连接策略行情九频道，随后核对八周期。");});
                        if(dualMode)observer=new PublicObservationSocket(true);
                        else observer=new PublicObservationSocket();
                        observer.setVolumeStopListener(regression->rememberVolumeIncident(getContext(),regression));
                        liveSocket=observer;
                        if(id!=generation)return;
                        observer.start();
                        if(bracketMode){
                            while(id==generation&&observer.currentSession()==0L&&SystemClock.elapsedRealtime()-start<25000L){
                                if(observer.isClosed())break;
                                Thread.sleep(50L);
                            }
                            bracketSession=observer.currentSession();
                            if(!bracket.captureStarted(observer.captureClockStart(bracketSession))){
                                bracketText="完整时钟证据核验：实际连接起点未与前置证据绑定；"+bracket.reason();return;
                            }
                        }
                        while(id==generation&&!observer.readyForReads()&&SystemClock.elapsedRealtime()-start<25000){
                            if(observer.isClosed())break;
                            Thread.sleep(100);
                        }
                        if(!observer.readyForReads()||id!=generation){
                            liveReason=dualMode?"逐笔成交通道或心跳未确认":"九频道或心跳未确认";return;
                        }
                        ui.post(()->{if(id==generation)status.setText("正在核验初始实时消息，尚未读取收盘行情。");});
                        java.util.concurrent.atomic.AtomicReference<LiveFrameBuffer.Snapshot> deniedPrefix=
                            bracketMode?new java.util.concurrent.atomic.AtomicReference<>():null;
                        String referenceEvidence=bracketMode&&bracket!=null
                            ?ClockReferenceEvidence.provisional(bracketSession,bracket.provisionalSamples(),networkBefore):null;
                        String prefix=checkInitialFrames(id,run,observer,start+ClosedPairPolicy.LIVE_BUDGET_MS,deniedPrefix,referenceEvidence);
                        boolean conditionalCollection=bracketMode&&referenceEvidence!=null&&"条件校时继续读取".equals(prefix);
                        if(!("继续读取".equals(prefix)||conditionalCollection)||!observer.readyForReads()||id!=generation){
                            liveReason=("继续读取".equals(prefix)||conditionalCollection)?"初始实时会话已失效":prefix;
                            // Preserve original strict rejection; no candle or risk REST
                            // reads can be reached. Only the exact parser receipt for an
                            // aligned but future K-line may trigger partial time evidence.
                            if(bracketMode&&id==generation&&bracketProbe==bracketReader&&deniedPrefix!=null){
                                final LiveFrameBuffer.Snapshot rejected=deniedPrefix.getAndSet(null);
                                if(rejected!=null&&rejected.session==bracketSession){
                                    java.util.ArrayList<CaptureClockBracket.Point> points=new java.util.ArrayList<>();
                                    for(LiveFrameBuffer.Frame frame:rejected.frames)
                                        points.add(new CaptureClockBracket.Point(frame.wall,frame.elapsed));
                                    var note=RejectedPrefixClockNote.bind(prefix,points);
                                    if(note!=null){
                                        // Stop this exact WS before any clock request.
                                        // Do not send chunks(), do not synthesize REST
                                        // and do not set complete/livePacket.
                                        var frozen=observer.freezeDeniedPrefix(bracketSession,rejected);
                                        if(frozen!=null&&bracket.captureEnded(frozen)){
                                            stage="初始前检拒绝（仅部分时间证据）";
                                            ui.post(()->{if(id==generation&&bracketProbe==bracketReader)
                                                status.setText("初始行情已拒绝（REST未读），正在完成部分时钟证据，不发布。");});
                                            var partial=bracket.finishRejectedPrefix(0,points);
                                            bracketText=note.describe(partial);
                                        }else bracketText="前检拒绝：无法绑定原会话终点；原行情仍阻断。";
                                    }
                                }
                            }
                            return;
                        }
                    }
                    final PublicObservationSocket transport=observer;
                    sampler=new ClosedPairPolicy(clock,start+ClosedPairPolicy.LIVE_BUDGET_MS);
                    final HistoricalReadPacer historyPacer=independentHistory
                        ?new HistoricalReadPacer(clock,start+ClosedPairPolicy.LIVE_BUDGET_MS):null;
                    final RollingRequestPacer requestPacer=rollingMode?new RollingRequestPacer(clock):null;
                    final java.util.function.BooleanSupplier rollingActive=()->id==generation&&transport.readyForReads();
                    final long acquisitionDeadline=start+ClosedPairPolicy.LIVE_BUDGET_MS;
                    final ClosedPairPolicy.Reader<JSONObject> candleReader=(period,end)->{
                        if(requestPacer!=null)
                            return ClosedBarReader.readCandles(period,end,requestPacer.call(acquisitionDeadline,rollingActive));
                        if(historyPacer!=null)historyPacer.beforeRead(()->id==generation);
                        JSONObject row=ClosedBarReader.readCandles(period,end);
                        if(historyPacer!=null)historyPacer.afterRead(row.optLong("requested",-1L),
                            row.optLong("received",-1L),()->id==generation);
                        return row;
                    };
                    stage="收盘及公开风控采集";
                    ClosedPairPolicy.Reason stopped=null;
                    long minuteEnd=0;
                    for(int i=0;i<PERIODS.length;i++){
                        if(id!=generation||(live&&!transport.readyForReads()))return;
                        // Read all three public risk inputs before the final 1m pair,
                        // using the same sampler and the same connected session.
                        if(live&&"1m".equals(PERIODS[i])){
                            for(String name:PublicRiskReader.INPUTS){
                                ClosedPairPolicy.Result<JSONObject> input=sampler.readOne(name,(key,end)->requestPacer==null?PublicRiskReader.read(key,end):
                                    PublicRiskReader.read(key,end,requestPacer.call(acquisitionDeadline,rollingActive)),rollingActive);
                                if(input.reason!=null){
                                    publicRiskFailure=input.reason;
                                    if(input.reason==ClosedPairPolicy.Reason.RATE_LIMIT){
                                        pauseAfterRateLimit(SystemClock.elapsedRealtime(),input.cooldownMs);
                                        liveReason=input.rateLabel(name);
                                    }else if(input.reason==ClosedPairPolicy.Reason.QUOTA_WAIT)liveReason=input.rateLabel(name);
                                    else liveReason=name+" · "+input.reason.label;
                                    return;
                                }
                                riskInputs.put(name,input.pages.get(0));
                                restTimingEntries.add(restTimingEntry(name,input.pages.get(0)));
                            }
                        }
                        String period=PERIODS[i];long step=PERIOD_MS[i];
                        long offset="1w".equals(period)?345600000L:0L;
                        JSONArray pair=new JSONArray();
                        ClosedPairPolicy.Reason reason=stopped;
                        if(reason==null){
                            ClosedPairPolicy.Result<JSONObject> read=independentHistory&&"1m".equals(period)
                                ?sampler.readHistoricalMinute(candleReader,()->id==generation,historyPacer)
                                :sampler.read(period,step,offset,candleReader,()->id==generation&&(!live||transport.readyForReads()));
                            reason=read.reason;
                            if(reason==ClosedPairPolicy.Reason.CANCELLED)return;
                            if(reason==ClosedPairPolicy.Reason.RATE_LIMIT){
                                pauseAfterRateLimit(SystemClock.elapsedRealtime(),read.cooldownMs);
                                stopped=reason;
                                if(live){liveReason=read.rateLabel(period);return;}
                            } else if(reason==ClosedPairPolicy.Reason.QUOTA_WAIT){
                                stopped=reason;
                                if(live){liveReason=read.rateLabel(period);return;}
                            } else if(reason==ClosedPairPolicy.Reason.DEADLINE)stopped=reason;
                            if(reason!=null){liveReason=independentHistory?period+" · "+reason.label:reason.label;return;}
                            for(JSONObject row:read.pages){pair.put(row);if(live)restTimingEntries.add(restTimingEntry(period,row));}
                            if(live&&"1m".equals(period)&&reason==null&&read.pages.size()==2)
                                minuteEnd=read.pages.get(0).getLong("end");
                        }
                        final int done=i+1;final String packet=pair.toString();
                        final String failure=reason==null?"":reason.label;
                        ui.post(()->{
                            if(id!=generation||web==null)return;
                            send("window.pushClosedFeed?.("+run+","+JSONObject.quote(period)+","+JSONObject.quote(packet)+","+JSONObject.quote(failure)+")");
                            status.setText("已读取 "+done+"/8 个周期。缺失或不一致会标为不可用。");
                        });
                    }
                    complete=id==generation;
                    if(live&&complete){
                        LiveFrameBuffer.Snapshot snapshot=observer.awaitFreshCapture(observer.currentSession(),minuteEnd,
                            start+ClosedPairPolicy.LIVE_BUDGET_MS,()->id==generation,rollingMode&&dualMode);
                        if(snapshot!=null){
                            if(!bracketMode)livePacket=rollingMode?encode(snapshot,riskInputs,rollingIncidents,dualMode):encode(snapshot,riskInputs);
                            captureWall=snapshot.wall;captureElapsed=snapshot.elapsed;
                            captureStartWall=snapshot.startWall;captureStartElapsed=snapshot.startElapsed;
                            stage=hold?"同连接影子核验":"完整采集复核";
                            if(bracketMode){
                                // Freeze the exact capture and disconnect before auxiliary HTTP.
                                // No later quote/price is imported into this original recording.
                                observer.close();
                                final boolean bracketEndBound=snapshot.session==bracketSession&&
                                    bracket.captureEnded(new CaptureClockBracket.Point(snapshot.wall,snapshot.elapsed));
                                // Send the original immutable packet NOW, before waiting at
                                // least 17.5s for the five post-clock samples. The WebView
                                // keeps the strict original 15s capture-age rejection.
                                final String originalCapture=encode(snapshot,riskInputs);
                                if(!ui.post(()->{
                                    if(id!=generation||run!=job||web==null||bracketProbe!=bracketReader||
                                        getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
                                    chunks(run,originalCapture,false);
                                })){
                                    liveReason="原始行情证据未能及时送达，已阻断";return;
                                }
                                livePacket=originalCapture;
                                if(bracketEndBound){
                                    java.util.ArrayList<CaptureClockBracket.Point> points=new java.util.ArrayList<>();
                                    for(LiveFrameBuffer.Frame frame:snapshot.frames)points.add(new CaptureClockBracket.Point(frame.wall,frame.elapsed));
                                    ui.post(()->{if(id==generation&&bracketProbe==bracketReader)status.setText("行情已冻结，正在核对本轮后置时钟证据（最多5次，不发布）。");});
                                    CaptureClockBracket.Result proof=bracket.finish(sampler.attempts(),restTimingEntries,points);
                                    if(proof!=null&&proof.endBounds!=null){
                                        bracketText="完整时钟证据（条件区间，非实时准入） · 19/19 REST · "+points.size()+"条原始行情时点 · 接口时间相对手机墙钟 ["+
                                            (proof.endBounds.lo-snapshot.wall)+", "+(proof.endBounds.hi-snapshot.wall)+"]ms；不调整手机时钟，不放行策略。\n"+BracketMarketClockNote.describe(proof,snapshot,restTimingEntries);
                                        final String reference=ClockReferenceEvidence.complete(snapshot.session,sampler.attempts(),
                                            bracket.takeFullReferenceSamples(),networkBefore,ClockReferenceEvidence.networkClock());
                                        if(reference!=null){
                                            // Historical-only bounded second receipt. Original capture is already
                                            // replayed with raw wall time. No strategy profile, ready flag or risk worker.
                                            ui.post(()->{
                                                if(id!=generation||run!=job||web==null||bracketProbe!=bracketReader||
                                                    getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
                                                referenceChunks(run,originalCapture,reference);
                                            });
                                        }else bracketText+="\n条件校时证据缺少独立系统时钟或完整样本，不作校时判断。";
                                    }else bracketText="完整时钟证据未通过；"+bracket.reason()+"。原行情拒绝保持有效。";
                                }else bracketText="完整时钟证据未通过：实际会话终点无效。";
                            }
                            if(rollingMode){
                                if(sampler.attempts()!=RestClockLedger.COUNT||restTimingEntries.size()!=RestClockLedger.COUNT){
                                    liveReason="初次持续会话必须具有完整19次独立读取；已阻断";return;
                                }
                                RollingOutcome rolling=continueRolling(id,run,clock,start,observer,snapshot,livePacket,restTimingEntries,selectedRisk,rollingIncidents,requestPacer);
                                liveReason=rolling.reason;rollingCause=rolling.cause;
                            }else if(hold){
                                rehearsalState=rehearse(id,run,start,observer,riskInputs,livePacket,selectedRisk);
                            }
                        }
                        else liveReason="实时会话中断或采集超时";
                    }
                } catch(InterruptedException e){Thread.currentThread().interrupt();}
                catch(RollingInitialGateDenied denied){liveReason="首次独立核验未通过 · "+denied.code;}
                catch(Exception e){liveReason="实时证据读取异常";}
                finally {
                    final RollingReconnectPolicy.Cause priorRollingCause=rollingCause;
                    final String priorLiveReason=liveReason;
                    if(observer!=null){
                        observer.close();
                        String timing=observer.timingFailure();
                        if(rollingMode&&timing!=null)rollingCause=RollingReconnectPolicy.Cause.TERMINAL;
                        // Preserve more-specific REST rate limits, quotas and
                        // other actual failures rather than overwrite them.
                        if(timing!=null&&((rollingMode&&"连接中断或前台会话已停止".equals(liveReason))||LiveRecoveryWindow.shouldPreferTransportFailure(liveReason,
                            livePacket!=null,publicRiskFailure))){
                            liveReason=timing;volumeCause=observer.volumeRegression();rollingCause=RollingReconnectPolicy.Cause.TERMINAL;
                        }
                    }
                    final FormingVolumeStop.Regression regression=observer==null?null:observer.volumeRegressionReceipt();
                    if(regression!=null){
                        // The listener persists the incident immediately after socket
                        // close. Repeat idempotently before releasing the process owner.
                        rememberVolumeIncident(getContext(),regression);
                        boolean specificRestFailure=false;
                        for(ClosedPairPolicy.Reason failure:ClosedPairPolicy.Reason.values())
                            if(failure!=ClosedPairPolicy.Reason.CANCELLED&&failure.label.equals(priorLiveReason))specificRestFailure=true;
                        if(rollingMode&&!specificRestFailure&&priorRollingCause!=RollingReconnectPolicy.Cause.NETWORK&&
                            priorRollingCause!=RollingReconnectPolicy.Cause.RATE_LIMIT&&priorRollingCause!=RollingReconnectPolicy.Cause.QUOTA_WAIT&&
                            (publicRiskFailure==null||publicRiskFailure==ClosedPairPolicy.Reason.CANCELLED)){
                            rollingCause=RollingReconnectPolicy.Cause.VOLUME;
                            liveReason="已隔离同根"+regression.affectedPeriod()+"累计成交量回退；"+volumeWaitText();
                        }
                    }
                    // Preserve the actual native first-close receipt alongside an
                    // endpoint cancellation. Do not change typed recovery causes,
                    // original risk gates, or other modes' terminal messages.
                    if(rollingMode&&observer!=null){
                        String receipt=observer.terminationSummary();
                        if(receipt!=null)liveReason+=" · 原生终止证据："+receipt;
                        // Bounded public request coordinates, even when 19/19
                        // is not reached. Preserve failure stage and attempted
                        // count without exposing response bodies or risk input.
                        try{
                            android.util.Log.i("BTCObservation","acquisition_end attempts="+
                                (sampler==null?0:sampler.attempts())+" completed="+restTimingEntries.size()+
                                " retry="+rollingCause+" reason="+liveReason);
                            for(RestClockLedger.Entry e:restTimingEntries)
                                android.util.Log.i("BTCObservation","REST_COMPLETED "+e.label+
                                    " requested="+e.requested+" received="+e.received+
                                    " requested_elapsed="+e.requestedElapsed+" received_elapsed="+e.receivedElapsed);
                        }catch(RuntimeException ignored){}
                    }
                    liveSocket=null;
                    if(bracketReader!=null){
                        try{bracketReader.close();}catch(RuntimeException ignored){}
                        // End-of-diagnostic cooldown is conservative; no second
                        // automatic acquisition immediately after the extra reads.
                        markAcquisitionStart(SystemClock.elapsedRealtime());
                    }
                    // Preserve the 60-second acquisition spacing after the
                    // *last* continuous read, including cancellation/failure.
                    if(rollingMode)markRollingEnd(SystemClock.elapsedRealtime());
                    final long expectedStart=lastAcquisitionStart();
                    OWNER.set(false);
                    final boolean finished=complete;
                    final String captured=livePacket,reason=liveReason,held=rehearsalState;
                    final RollingReconnectPolicy.Cause retryCause=rollingCause;
                    final long anchorWall=captureWall,anchorElapsed=captureElapsed;
                    final long at=bracketMode&&captureWall>0L?captureWall:System.currentTimeMillis();
                    final String finalStage=stage;final int attempts=sampler==null?0:sampler.attempts();
                    final String restTiming=RestClockLedger.audit(captureStartWall,captureStartElapsed,anchorWall,anchorElapsed,attempts,restTimingEntries).receipt()+
                        (bracketMode?"\n"+bracketText:"");
                    final long finishedElapsed=SystemClock.elapsedRealtime();
                    final long newHistoryStart=recoveryStartWall;
                    // A bracket can be interrupted before 19/19 reads by a real
                    // forming-volume regression. Discard that capture; permit just
                    // the existing one-shot independent 1m closed-history route.
                    // No second WS/clock-bracket, old pages, real-ready or strategy.
                    final LiveRecoveryWindow recovery=live&&!rollingMode&&id==generation&&rateWait(finishedElapsed)==0L&&ClosedPairPolicy.PUBLIC_QUOTA.remaining(finishedElapsed)==0L
                        ?LiveRecoveryWindow.planForMode(bracketMode,previous!=null,!selectedRisk.isEmpty(),volumeCause,captured!=null,finishedElapsed,attempts,reason,regression):null;
                    ui.post(()->{
                        if(id!=generation||run!=job||web==null)return;
                        if(bracketReader!=null&&bracketProbe==bracketReader)bracketProbe=null;
                        if(rollingMode){
                            send("window.endRollingRun?.("+run+")");
                            if(armRollingRecovery(id,run,selectedRisk,reason,retryCause,expectedStart))return;
                            rollingRunning=false;
                            status.setText("持续会话已结束；"+reason+"。所有实时结果失效，不发布策略。");
                            enable(ready);return;
                        }
                        enable(ready);
                        if(live){
                            if(held!=null)send("window.finishNativeRehearsal?.("+run+","+JSONObject.quote(held)+")");
                            else if(captured==null)send("window.failLiveEvidence?.("+run+","+JSONObject.quote(reason)+")");
                            else if(!bracketMode)chunks(run,captured,false);
                            // Explicit bracket mode already sent the immutable capture
                            // before the post-clock group; never replay it again here.
                        }
                        // Ask the renderer for this run's bounded terminal receipt.
                        // Queue before closed-feed rendering expiry can clear the web panel.
                        if(live&&recovery!=null&&run==job&&getWindowVisibility()==VISIBLE&&isAttachedToWindow())armRecovery(id,run,recovery,expectedStart);
                        if(live){
                            if(bracketMode)showLiveReceipt(id,run,at,finalStage,attempts,recovery,previous,regression,anchorWall,anchorElapsed,restTiming,false);
                            else showLiveReceipt(id,run,at,finalStage,attempts,recovery,previous,regression,anchorWall,anchorElapsed,restTiming);
                        }
                        if(finished){
                            if(historicalRecovery){
                                // Pass only time coordinates, never rejected OHLCV or old pages.
                                String evidence="{\"open\":"+previous.firstRegression.affectedMinuteOpen()
                                    +",\"priorReceipt\":"+previous.firstRegression.receivedWall()+",\"start\":"+newHistoryStart+"}";
                                send("window.finishClosedFeed?.("+run+","+at+","+JSONObject.quote(evidence)+")");
                                status.setText("独立历史收盘复核已结束，请看下方核验结论。实时准入仍未通过，不发布策略。"+previous.firstDiagnostic());
                            }else if(independentHistory){
                                String evidence="{\"start\":"+newHistoryStart+"}";
                                send("window.finishIndependentHistory?.("+run+","+at+","+JSONObject.quote(evidence)+")");
                                status.setText("独立历史双读已结束，请看下方核验结论；未进行实时准入，不发布策略。");
                            }else{
                                send("window.finishClosedFeed?.("+run+","+at+")");
                            }
                        }
                        else if(!live){send("window.cancelClosedFeed?.()");
                            status.setText(historicalRecovery?"独立历史收盘复核未完成；实时准入仍阻断，不发布策略。"+reason+"。"+previous.firstDiagnostic():"独立历史核验未完成；不显示部分结果，不发布策略。"+reason+"。");}
                    });
                }
            });
        }catch(RuntimeException e){if(rollingMode)rollingRunning=false;OWNER.set(false);closeLive();send("window.cancelClosedFeed?.()");enable(ready);status.setText("本地读取任务未能启动。");}
    }
}
