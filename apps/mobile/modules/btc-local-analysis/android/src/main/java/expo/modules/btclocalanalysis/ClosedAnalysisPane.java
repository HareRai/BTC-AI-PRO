package expo.modules.btclocalanalysis;

import android.content.Context;
import android.graphics.Color;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.net.Uri;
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
    private static synchronized void pauseAfterRateLimit(long now) { rateLimitedUntil=now+120000; }
    private static synchronized boolean claim(long now) {
        if (now < rateLimitedUntil || now - lastStart < 60000 || !OWNER.compareAndSet(false,true)) return false;
        lastStart=now;return true;
    }
    private final Handler ui = new Handler(Looper.getMainLooper());
    private ExecutorService executor;
    private WebView web;
    private final Button refresh, liveRefresh;
    private volatile PublicObservationSocket liveSocket;
    private String riskDraft="";
    private final TextView status;
    private boolean dark, ready;
    private volatile int generation;
    private int job;

    public ClosedAnalysisPane(Context context) {
        super(context);
        setOrientation(VERTICAL);
        status = new TextView(context);
        status.setText("正在加载本地分析引擎。");
        refresh = new Button(context);
        refresh.setText("读取真实收盘 K 线");
        refresh.setEnabled(false);
        refresh.setOnClickListener(v -> poll(false));
        liveRefresh=new Button(context);
        liveRefresh.setText("实时行情准入核验（不发布）");
        liveRefresh.setEnabled(false);
        liveRefresh.setOnClickListener(v -> poll(true));
        addView(refresh,new LayoutParams(-1,-2));
        addView(liveRefresh,new LayoutParams(-1,-2));
        addView(status,new LayoutParams(-1,-2));
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        executor=Executors.newSingleThreadExecutor();
        ready=false;enable(false);
        web=new WebView(getContext());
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
        generation++;closeLive();riskDraft="";ready=false;enable(false);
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
            generation++;closeLive();riskDraft="";
            send("window.cancelClosedFeed?.()");
            if(refresh!=null&&liveRefresh!=null)enable(false);
            if(status!=null)status.setText("页面不可见，已清除分析结果。");
        } else if(refresh!=null&&liveRefresh!=null) enable(ready);
    }
    public void setRiskDraft(String value){
        // In-memory only. Empty string means no explicit reference profile.
        if(value==null||value.length()>4096)value="";
        if(!riskDraft.equals(value)){
            riskDraft=value;generation++;closeLive();
            send("window.cancelClosedFeed?.()");
            if(refresh!=null&&liveRefresh!=null)enable(ready);
        }
    }
    public void setDark(boolean value) {
        dark=value;
        setBackgroundColor(Color.parseColor(dark?"#111F30":"#FFFFFF"));
        status.setTextColor(Color.parseColor(dark?"#E2EAF6":"#263A51"));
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

    private void enable(boolean value){refresh.setEnabled(value);liveRefresh.setEnabled(value);}
    private void closeLive(){PublicObservationSocket q=liveSocket;if(q!=null)q.close();}
    private static String encode(LiveFrameBuffer.Snapshot snapshot,JSONObject riskInputs) throws org.json.JSONException {
        JSONArray frames=new JSONArray();
        for(LiveFrameBuffer.Frame f:snapshot.frames)
            frames.put(new JSONObject().put("wall",f.wall).put("elapsed",f.elapsed).put("raw",f.raw));
        JSONObject packet=new JSONObject().put("session",snapshot.session).put("startWall",snapshot.startWall)
            .put("startElapsed",snapshot.startElapsed).put("wall",snapshot.wall).put("elapsed",snapshot.elapsed)
            .put("frames",frames).put("riskInputs",riskInputs);
        byte[] bytes=packet.toString().getBytes(StandardCharsets.UTF_8);
        if(bytes.length>12*1024*1024)throw new IllegalArgumentException("采集证据过大");
        return Base64.encodeToString(bytes,Base64.NO_WRAP);
    }
    private void poll(boolean live){
        final ExecutorService pool=executor;
        final long start=SystemClock.elapsedRealtime();
        if(!ready||pool==null||getWindowVisibility()!=VISIBLE||!isAttachedToWindow())return;
        if(!claim(start)){status.setText("已有读取任务、尚未达到60秒间隔或限流冷却中。");return;}
        final int id=generation, run=++job;
        enable(false);
        status.setText(live?"正在连接策略行情九频道，随后核对八周期。":"正在核对八周期，每个周期读取两次（约40秒起）。");
        send("window.beginClosedFeed?.("+run+")");
        if(live)send("window.beginLiveEvidence?.("+run+","+JSONObject.quote(riskDraft)+")");
        try{
            pool.execute(()->{
                boolean complete=false;
                PublicObservationSocket observer=null;
                String livePacket=null;
                String liveReason="实时连接或证据未就绪";
                JSONObject riskInputs=new JSONObject();
                try {
                    if(live){
                        observer=new PublicObservationSocket();
                        liveSocket=observer;
                        if(id!=generation)return;
                        observer.start();
                        while(id==generation&&!observer.readyForReads()&&SystemClock.elapsedRealtime()-start<25000){
                            if(observer.isClosed())break;
                            Thread.sleep(100);
                        }
                        if(!observer.readyForReads()||id!=generation){
                            liveReason="九频道或心跳未确认";return;
                        }
                    }
                    final PublicObservationSocket transport=observer;
                    ClosedPairPolicy sampler=new ClosedPairPolicy(new ClosedPairPolicy.Clock(){
                        public long wall(){return System.currentTimeMillis();}
                        public long elapsed(){return SystemClock.elapsedRealtime();}
                        public void sleep(long duration) throws InterruptedException {Thread.sleep(duration);}
                    },start+95000L);
                    ClosedPairPolicy.Reason stopped=null;
                    for(int i=0;i<PERIODS.length;i++){
                        if(id!=generation||(live&&transport.currentSession()==0))return;
                        // Read all three public risk inputs before the final 1m pair,
                        // using the same sampler and the same connected session.
                        if(live&&"1m".equals(PERIODS[i])){
                            for(String name:PublicRiskReader.INPUTS){
                                ClosedPairPolicy.Result<JSONObject> input=sampler.readOne(name,PublicRiskReader::read,()->id==generation&&transport.currentSession()!=0);
                                if(input.reason!=null){
                                    if(input.reason==ClosedPairPolicy.Reason.RATE_LIMIT)pauseAfterRateLimit(SystemClock.elapsedRealtime());
                                    liveReason=name+" · "+input.reason.label;return;
                                }
                                riskInputs.put(name,input.pages.get(0));
                            }
                        }
                        String period=PERIODS[i];long step=PERIOD_MS[i];
                        long offset="1w".equals(period)?345600000L:0L;
                        JSONArray pair=new JSONArray();
                        ClosedPairPolicy.Reason reason=stopped;
                        if(reason==null){
                            ClosedPairPolicy.Result<JSONObject> read=sampler.read(period,step,offset,
                                ClosedBarReader::readCandles,()->id==generation&&(!live||transport.currentSession()!=0));
                            reason=read.reason;
                            if(reason==ClosedPairPolicy.Reason.CANCELLED)return;
                            if(reason==ClosedPairPolicy.Reason.RATE_LIMIT){
                                pauseAfterRateLimit(SystemClock.elapsedRealtime());
                                stopped=reason;
                                if(live){liveReason=reason.label;return;}
                            } else if(reason==ClosedPairPolicy.Reason.DEADLINE)stopped=reason;
                            if(live&&reason!=null){liveReason=reason.label;return;}
                            for(JSONObject row:read.pages)pair.put(row);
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
                        LiveFrameBuffer.Snapshot snapshot=observer.snapshot(observer.currentSession());
                        if(snapshot!=null)livePacket=encode(snapshot,riskInputs);
                        else liveReason="实时会话中断或采集超时";
                    }
                } catch(InterruptedException e){Thread.currentThread().interrupt();}
                catch(Exception e){liveReason="实时证据读取异常";}
                finally {
                    if(observer!=null)observer.close();
                    liveSocket=null;
                    OWNER.set(false);
                    final boolean finished=complete;
                    final String captured=livePacket,reason=liveReason;
                    final long at=System.currentTimeMillis();
                    ui.post(()->{
                        if(id!=generation||web==null)return;
                        enable(ready);
                        if(live){
                            if(captured==null)send("window.failLiveEvidence?.("+run+","+JSONObject.quote(reason)+")");
                            else {
                                int count=(captured.length()+32767)/32768;
                                for(int n=0;n<count;n++){
                                    String chunk=captured.substring(n*32768,Math.min(captured.length(),(n+1)*32768));
                                    send("window.pushLiveEvidenceChunk?.("+run+","+n+","+count+","+JSONObject.quote(chunk)+")");
                                }
                                send("window.finishLiveEvidence?.("+run+")");
                            }
                        }
                        if(finished){send("window.finishClosedFeed?.("+run+","+at+")");
                            status.setText("读取结束。下方仅为收盘条件观察，不发布真实策略单。");}
                        else {if(!live)send("window.cancelClosedFeed?.()");
                            status.setText(live?"实时核验未通过，未生成策略单。":"读取已中断，请重试。");}
                    });
                }
            });
        }catch(RuntimeException e){OWNER.set(false);enable(ready);status.setText("本地读取任务未能启动。");}
    }
}
