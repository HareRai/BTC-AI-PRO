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

public final class MainActivity extends Activity {
    private static final String ORIGIN = "appassets.androidplatform.net";
    private static final String ENTRY = "https://" + ORIGIN + "/index.html";
    private static final String QUOTE = "https://open-api.bingx.com/openApi/swap/v2/quote/price?symbol=BTC-USDT";
    private static final long MAX_AGE = 15000L;
    private static final Set<String> FILES = new HashSet<>(Arrays.asList(
        "index.html", "lab.css", "lab.js", "lab.py", "source-subset.json", "pyodide.js",
        "pyodide.asm.mjs", "pyodide.asm.js", "pyodide.mjs", "pyodide.asm.wasm", "python_stdlib.zip",
        "pyodide-lock.json"
    ));
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private WebView web;
    private TextView market;
    private Button refresh;
    private boolean active;
    private int generation;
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
        market = new TextView(this);
        market.setTextSize(17);
        market.setText("实时公开报价：尚未检查");
        root.addView(market);
        refresh = new Button(this);
        refresh.setText("检查 BingX 实时报价");
        refresh.setOnClickListener(v -> poll());
        root.addView(refresh);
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
        if (!active || busy || SystemClock.elapsedRealtime()-lastStart < 5000L) return;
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
        if (!busy) refresh.setEnabled(true);
    }
    @Override protected void onPause() {
        active=false;
        generation++;
        clearAtElapsed=0;
        ui.removeCallbacks(expired);
        market.setText("实时公开报价：已清除，请重新检查");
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
