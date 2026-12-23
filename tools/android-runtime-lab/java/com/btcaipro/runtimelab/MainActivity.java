package com.btcaipro.runtimelab;

import android.app.Activity;
import android.os.Bundle;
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
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.math.BigDecimal;
import java.util.Collections;
import java.util.Set;
import java.util.HashSet;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;
import org.json.JSONArray;

public final class MainActivity extends Activity {
    private static final String ORIGIN = "appassets.androidplatform.net";
    private static final String ENTRY = "https://" + ORIGIN + "/index.html";
    private static final String QUOTE = "https://open-api.bingx.com/openApi/swap/v2/quote/price?symbol=BTC-USDT";
    private static final String KLINES = "https://open-api.bingx.com/openApi/swap/v3/quote/klines?symbol=BTC-USDT";
    private static final String[] PERIODS = {"1w","1d","4h","1h","30m","15m","5m","1m"};
    private static final long[] PERIOD_MS = {604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L,60000L};
    private static final long MAX_AGE = 15000L;
    private static final Set<String> FILES = new HashSet<>(Arrays.asList(
        "index.html", "lab.css", "lab.js", "lab.py", "closed_feed.py", "socket-check.js", "quote.js", "publicMarketSocket.js", "source-subset.json", "pyodide.js",
        "pyodide.asm.mjs", "pyodide.asm.js", "pyodide.mjs", "pyodide.asm.wasm", "python_stdlib.zip",
        "pyodide-lock.json"
    ));
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private WebView web;
    private TextView market;
    private Button refresh;
    private boolean active;
    private volatile int generation;
    private Button candleRefresh;
    private TextView candleStatus;
    private boolean candleBusy;
    private long candleLastStart = -60000L;
    private int candleJob;
    private boolean busy;
    private long lastStart = -5000L;
    private long lastExchangeTime;
    private long clearAtElapsed;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(12 * getResources().getDisplayMetrics().density);
        root.setPadding(pad,pad,pad,pad);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int l = insets.getSystemWindowInsetLeft(), t = insets.getSystemWindowInsetTop();
            int r = insets.getSystemWindowInsetRight(), b = insets.getSystemWindowInsetBottom();
            v.setPadding(pad+l,pad+t,pad+r,pad+b);
            return insets.consumeSystemWindowInsets();
        });
        market = new TextView(this);
        market.setTextSize(17);
        market.setText("实时公开报价：尚未检查");
        root.addView(market);
        refresh = new Button(this);
        refresh.setText("检查 BingX 实时报价");
        refresh.setOnClickListener(v -> poll());
        root.addView(refresh);
        candleRefresh = new Button(this);
        candleRefresh.setText("读取真实收盘 K 线");
        candleRefresh.setOnClickListener(v -> pollCandles());
        root.addView(candleRefresh);
        candleStatus = new TextView(this);
        candleStatus.setText("八周期行情：尚未请求。策略发布未开放。");
        root.addView(candleStatus);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSupportMultipleWindows(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                String f = u.getPath();
                if (!"GET".equals(req.getMethod()) || !"https".equals(u.getScheme())
                    || !ORIGIN.equals(u.getEncodedAuthority()) || u.getEncodedQuery() != null
                    || f == null || f.length() < 2 || !FILES.contains(f.substring(1))) return denied();
                f=f.substring(1);
                try {
                    return new WebResourceResponse(mime(f), binary(f) ? null : "UTF-8", getAssets().open(f));
                } catch (Exception e) { return denied(); }
            }
        });
        root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
        setContentView(root);
        web.loadUrl(ENTRY);
    }

    private static boolean binary(String f) { return f.endsWith(".wasm") || f.endsWith(".zip"); }
    private static String mime(String f) {
        if (f.endsWith(".wasm")) return "application/wasm";
        if (f.endsWith(".zip")) return "application/zip";
        if (f.endsWith(".js") || f.endsWith(".mjs")) return "application/javascript";
        if (f.endsWith(".html")) return "text/html";
        if (f.endsWith(".css")) return "text/css";
        if (f.endsWith(".json")) return "application/json";
        return "text/plain";
    }

    private static WebResourceResponse denied() {
        return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",
            Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
    }

    private final Runnable expired = () -> {
        if (active && clearAtElapsed != 0 && SystemClock.elapsedRealtime() >= clearAtElapsed) {
            clearAtElapsed = 0;
            market.setText("实时公开报价：已过期，已隐藏。策略保持关闭。");
        }
    };
    private void poll() {
        if (!active || busy || candleBusy || SystemClock.elapsedRealtime()-lastStart < 5000L) return;
        busy=true;
        refresh.setEnabled(false);
        lastStart=SystemClock.elapsedRealtime();
        final int id=generation;
        final long started=lastStart;
        worker.execute(() -> {
            String price=null;
            long time=0;
            try {
                HttpsURLConnection connection=(HttpsURLConnection)new URL(QUOTE).openConnection();
                try {
                    connection.setConnectTimeout(4000);
                    connection.setReadTimeout(4000);
                    connection.setInstanceFollowRedirects(false);
                    connection.setUseCaches(false);
                    connection.setRequestProperty("Accept", "application/json");
                    if (connection.getResponseCode()!=200) throw new IllegalStateException();
                    ByteArrayOutputStream bytes=new ByteArrayOutputStream();
                    try (InputStream in=connection.getInputStream()) {
                        byte[] chunk=new byte[1024];
                        int n;
                        while ((n=in.read(chunk))!=-1) {
                            if (bytes.size()+n>16384 || SystemClock.elapsedRealtime()-started>8000L)
                                throw new IllegalStateException();
                            bytes.write(chunk,0,n);
                        }
                    }
                    JSONObject obj=new JSONObject(new String(bytes.toByteArray(),StandardCharsets.UTF_8));
                    JSONObject data=obj.getJSONObject("data");
                    if (!"0".equals(String.valueOf(obj.get("code"))) || !"BTC-USDT".equals(data.getString("symbol"))
                        || !(data.get("time") instanceof Number)) throw new IllegalStateException();
                    time=data.getLong("time");
                    String raw=data.getString("price");
                    if (!raw.matches("[0-9]{1,12}(\\.[0-9]{1,12})?") || new BigDecimal(raw).signum()<=0)
                        throw new IllegalStateException();
                    price=raw;
                } finally { connection.disconnect(); }
            } catch (Exception ignored) { price=null; }
            final String displayed=price;
            final long stamped=time;
            ui.post(() -> receive(id, started, displayed, stamped));
        });
    }
    private void sendToLocalPage(String statement) {
        if (web != null) web.evaluateJavascript(statement, null);
    }

    private void pollCandles() {
        if (!active || candleBusy || busy) return;
        if (SystemClock.elapsedRealtime() - candleLastStart < 60000L) {
            candleStatus.setText("请间隔 60 秒后再读取。");
            return;
        }
        candleLastStart = SystemClock.elapsedRealtime();
        candleBusy = true;
        candleRefresh.setEnabled(false);
        refresh.setEnabled(false);
        final int id = generation;
        final int job = ++candleJob;
        candleStatus.setText("正在读取八周期，每个周期核对两次（约 40 秒起）。");
        sendToLocalPage("window.beginClosedFeed?.(" + job + ")");
        worker.execute(() -> {
            long last = -2500L;
            boolean finished = true;
            for (int i = 0; i < PERIODS.length; i++) {
                if (id != generation || Thread.currentThread().isInterrupted()
                    || SystemClock.elapsedRealtime() - candleLastStart > 95000L) {
                    finished = false;
                    break;
                }
                String period = PERIODS[i];
                long step = PERIOD_MS[i];
                long offset = "1w".equals(period) ? 345600000L : 0L;
                long end = Math.floorDiv(System.currentTimeMillis() - offset, step) * step + offset;
                JSONArray pair = new JSONArray();
                for (int attempt = 0; attempt < 2; attempt++) {
                    if (id != generation) break;
                    try {
                        Thread.sleep(Math.max(0L, 2500L - (SystemClock.elapsedRealtime() - last)));
                        if (id != generation) break;
                        last = SystemClock.elapsedRealtime();
                        pair.put(readCandles(period, end));
                    } catch (InterruptedException stop) {
                        Thread.currentThread().interrupt();
                        break;
                    } catch (Exception unavailable) { break; }
                }
                final String packet = pair.toString();
                final int done = i + 1;
                ui.post(() -> {
                    if (!active || generation != id) return;
                    sendToLocalPage("window.pushClosedFeed?.(" + job + "," +
                        JSONObject.quote(period) + "," + JSONObject.quote(packet) + ")");
                    candleStatus.setText("已读取 " + done + "/8 个周期。缺失或不一致会标为不可用。");
                });
            }
            final boolean complete = finished && !Thread.currentThread().isInterrupted();
            final long at = System.currentTimeMillis();
            ui.post(() -> {
                candleBusy = false;
                if (active) {
                    candleRefresh.setEnabled(true);
                    if (!busy) refresh.setEnabled(true);
                }
                if (!active || generation != id) return;
                if (complete) {
                    sendToLocalPage("window.finishClosedFeed?.(" + job + "," + at + ")");
                    candleStatus.setText("读取结束，请看下方真实收盘 K 线。策略发布仍未开放。");
                } else {
                    sendToLocalPage("window.cancelClosedFeed?.()");
                    candleStatus.setText("读取中断，未显示不完整快照。");
                }
            });
        });
    }

    private JSONObject readCandles(String period,long end) throws Exception {
        final long requested = System.currentTimeMillis();
        final long started = SystemClock.elapsedRealtime();
        HttpsURLConnection connection = (HttpsURLConnection)new URL(
            KLINES + "&interval=" + period + "&limit=500&endTime=" + (end-1)).openConnection();
        try {
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(4000);
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setRequestProperty("Accept","application/json");
            if (connection.getResponseCode() != 200) throw new IllegalStateException();
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (InputStream in = connection.getInputStream()) {
                byte[] chunk = new byte[4096];
                int n;
                while ((n = in.read(chunk)) != -1) {
                    if (bytes.size() + n > 262144 || SystemClock.elapsedRealtime() - started > 10000L)
                        throw new IllegalStateException();
                    bytes.write(chunk,0,n);
                }
            }
            long received = System.currentTimeMillis();
            JSONObject o = new JSONObject(new String(bytes.toByteArray(),StandardCharsets.UTF_8));
            if (!"0".equals(String.valueOf(o.get("code")))) throw new IllegalStateException();
            JSONArray list = o.getJSONArray("data");
            if (list.length() == 0 || list.length() > 500) throw new IllegalStateException();
            return new JSONObject().put("requested",requested).put("received",received)
                .put("end",end).put("rows",list);
        } finally { connection.disconnect(); }
    }

    private void receive(int id,long started,String price,long stamp) {
        busy=false;
        if (!active || id!=generation) {
            if (active) refresh.setEnabled(true);
            return;
        }
        ui.postDelayed(() -> { if (active && id==generation) refresh.setEnabled(true); },
            Math.max(0L, 5000L-(SystemClock.elapsedRealtime()-started)));
        long age=System.currentTimeMillis()-stamp;
        if (price==null || age<0 || age>=MAX_AGE || stamp<lastExchangeTime) {
            if (clearAtElapsed==0L) market.setText("实时公开报价：暂无新鲜报价。策略保持关闭。");
            return;
        }
        lastExchangeTime=stamp;
        clearAtElapsed=SystemClock.elapsedRealtime()+MAX_AGE-age;
        market.setText("BingX 实时报价：BTC-USDT  "+price+" USDT\n仅验证报价，不生成策略。");
        ui.removeCallbacks(expired);
        ui.postDelayed(expired,MAX_AGE-age);
    }
    @Override protected void onResume() {
        super.onResume();
        active=true;
        if (web!=null) web.onResume();
        if (!busy && !candleBusy) refresh.setEnabled(true);
    }
    @Override protected void onPause() {
        active=false;
        generation++;
        clearAtElapsed=0;
        ui.removeCallbacks(expired);
        market.setText("实时公开报价：已清除，请重新检查");
        candleStatus.setText("上一轮结果已清除，请重新读取。");
        sendToLocalPage("window.cancelClosedFeed?.(); window.stopPublicTicker?.()");
        if (web!=null) web.onPause();
        super.onPause();
    }
    @Override protected void onDestroy() {
        worker.shutdownNow();
        ui.removeCallbacksAndMessages(null);
        if (web!=null) web.destroy();
        super.onDestroy();
    }
}
