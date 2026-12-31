package org.btcaipro.timeauthoritylab;

import android.app.Instrumentation;
import android.os.Bundle;
import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.concurrent.*;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;
import org.json.JSONTokener;

/** Disposable emulator-only experiment. No market, account, strategy or app access. */
public final class ClockAuthorityInstrumentation extends Instrumentation {
    private static final String ENDPOINT = "https://open-api.bingx.com/openApi/swap/v2/server/time";
    private static final long GAP = 3500, DEADLINE = 8000;
    private long lastM = -1, lastW = -1;
    private int attempts;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    @Override public void onCreate(Bundle b) { super.onCreate(b); start(); }
    private static void require(boolean ok, String why) { if (!ok) throw new IllegalStateException(why); }
    private static boolean epoch(Object x) { return x instanceof Long && (Long)x >= 1500000000000L && (Long)x <= 9999999999999L; }
    private void emit(JSONObject row) {
        Bundle b=new Bundle(); b.putString("stream","\nAUTHORITY_RAW "+row+"\n"); sendStatus(0,b);
    }
    private void network(int group, String phase) throws Exception {
        long m0 = SystemClock.elapsedRealtime(), w0 = System.currentTimeMillis();
        JSONObject line = new JSONObject().put("kind", "network").put("group",group).put("phase",phase)
            .put("m0",m0).put("w0",w0);
        try { line.put("network",SystemClock.currentNetworkTimeClock().millis()); }
        catch (Exception error) { line.put("error",error.getClass().getSimpleName()); }
        line.put("w1",System.currentTimeMillis()).put("m1",SystemClock.elapsedRealtime());
        emit(line);
        require(line.has("network"),"network-time unavailable");
    }
    private JSONObject read(int group, int index) throws Exception {
        long m0 = SystemClock.elapsedRealtime(), w0 = System.currentTimeMillis();
        require(lastM < 0 || (m0-lastM >= GAP && w0-lastW >= GAP), "dual clock pace");
        require(++attempts <= 15,"experiment cap");
        JSONObject row = new JSONObject().put("kind","https").put("group",group).put("index",index)
            .put("url",ENDPOINT).put("attempt",attempts).put("m0",m0).put("w0",w0);
        emit(new JSONObject().put("kind","attempt").put("attempt",attempts).put("m0",m0).put("w0",w0));
        HttpsURLConnection c = null;
        try {
            c = (HttpsURLConnection)new URL(ENDPOINT).openConnection();
            c.setInstanceFollowRedirects(false); c.setUseCaches(false);
            c.setConnectTimeout(4000); c.setReadTimeout(4000);
            c.setRequestProperty("Accept","application/json"); c.setRequestProperty("Cache-Control","no-cache, no-store");
            c.setRequestMethod("GET");
            int status = c.getResponseCode(); row.put("status",status);
            JSONObject headers = new JSONObject();
            for (Map.Entry<String,List<String>> entry : c.getHeaderFields().entrySet()) {
                String k = entry.getKey();
                if (k!=null && (k.equalsIgnoreCase("Age") || k.equalsIgnoreCase("Date") || k.equalsIgnoreCase("Cache-Control") || k.equalsIgnoreCase("X-Cache") || k.equalsIgnoreCase("Retry-After") || k.equalsIgnoreCase("X-RateLimit-Requests-Remain") || k.equalsIgnoreCase("X-RateLimit-Requests-Expire")))
                    headers.put(k.toLowerCase(java.util.Locale.ROOT), new org.json.JSONArray(entry.getValue()));
            }
            row.put("headers",headers).put("tls",c.getCipherSuite()).put("finalUrl",c.getURL().toString());
            require(status==200 && ENDPOINT.equals(c.getURL().toString()),"HTTP/redirect refused");
            org.json.JSONArray age=headers.optJSONArray("age");
            require(age==null || (age.length()==1 && "0".equals(age.getString(0))),"cache-age refused");
            org.json.JSONArray cache=headers.optJSONArray("x-cache");
            require(cache==null || !cache.toString().toLowerCase(java.util.Locale.ROOT).contains("hit"),"cache-hit refused");
            org.json.JSONArray remain=headers.optJSONArray("x-ratelimit-requests-remain");
            require(remain==null || (remain.length()==1 && Integer.parseInt(remain.getString(0))>0),"quota exhausted/invalid");
            require(c.getContentLengthLong()<=8192,"oversize response");
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            try(InputStream in=c.getInputStream()) {
                byte[] b=new byte[1024]; int n;
                while((n=in.read(b))!=-1) {
                    require(out.size()+n<=8192 && SystemClock.elapsedRealtime()-m0<DEADLINE,"response size/deadline");
                    out.write(b,0,n);
                }
            }
            long w1=System.currentTimeMillis(), m1=SystemClock.elapsedRealtime();
            row.put("w1",w1).put("m1",m1);
            String body = new String(out.toByteArray(),StandardCharsets.UTF_8); row.put("body",body);
            JSONTokener tok = new JSONTokener(body);
            Object parsed=tok.nextValue(); require(parsed instanceof JSONObject && tok.nextClean()==0,"JSON response");
            JSONObject json=(JSONObject)parsed; Object code=json.get("code"), server=json.getJSONObject("data").get("serverTime");
            require(code instanceof Integer && (Integer)code==0 && epoch(server),"invalid API response");
            require(m1-m0<DEADLINE && m1>=m0 && Math.abs((w1-w0)-(m1-m0))<=5,"request clock/deadline");
            row.put("server",server).put("ok",true); return row;
        } catch(Exception e) {
            row.put("error",e.getClass().getSimpleName()).put("reason",String.valueOf(e.getMessage())).put("ok",false);
            if(!row.has("m1"))row.put("w1",System.currentTimeMillis()).put("m1",SystemClock.elapsedRealtime());
            return row;
        } finally {
            lastM=SystemClock.elapsedRealtime(); lastW=System.currentTimeMillis();
            emit(row); if(c!=null)c.disconnect();
        }
    }
    @Override public void onStart() {
        Bundle result=new Bundle();
        try {
            long start=SystemClock.elapsedRealtime();
            for(int group=0;group<3;group++) {
                // Separate groups; all attempts kept, no selection/retry on failure.
                long target=start+group*40000L;
                while(SystemClock.elapsedRealtime()<target)Thread.sleep(Math.max(1,Math.min(250,target-SystemClock.elapsedRealtime())));
                require(SystemClock.elapsedRealtime()-target<1000,"group missed schedule");
                network(group,"before");
                for(int i=0;i<5;i++) {
                    while(lastM>=0 && (SystemClock.elapsedRealtime()-lastM<GAP || System.currentTimeMillis()-lastW<GAP)) {
                        require(SystemClock.elapsedRealtime()-lastM<10000,"pacing wall discontinuity"); Thread.sleep(20);
                    }
                    final int g=group,j=i;
                    Future<JSONObject> call=executor.submit(()->read(g,j));
                    JSONObject row;
                    try { row=call.get(DEADLINE,TimeUnit.MILLISECONDS); }
                    catch(TimeoutException e) { call.cancel(true); throw new IllegalStateException("hard request deadline; no retry"); }
                    require(row.optBoolean("ok"),"HTTPS sample refused");
                }
                network(group,"after");
            }
            require(attempts==15,"incomplete observation");
            result.putString("stream","\nAUTHORITY_ACQUISITION_COMPLETE attempts=15 ready=false publish=false\n");
            finish(android.app.Activity.RESULT_OK,result);
        } catch(Throwable e) {
            result.putString("stream","\nAUTHORITY_ACQUISITION_REFUSED "+e.getClass().getSimpleName()+": "+e.getMessage()+" ready=false publish=false\n");
            finish(android.app.Activity.RESULT_CANCELED,result);
        } finally { executor.shutdownNow(); }
    }
}
