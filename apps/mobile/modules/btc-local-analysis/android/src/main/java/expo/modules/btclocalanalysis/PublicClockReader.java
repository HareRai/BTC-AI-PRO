package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;
import okhttp3.Call;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;

/** A single foreground auxiliary public-time probe; never accesses prices or account data. */
final class PublicClockReader implements AutoCloseable {
    private static final String URL="https://open-api.bingx.com/openApi/swap/v2/server/time";
    private final OkHttpClient client=new OkHttpClient.Builder()
        .connectTimeout(4,TimeUnit.SECONDS).readTimeout(4,TimeUnit.SECONDS)
        .followRedirects(false).followSslRedirects(false)
        .retryOnConnectionFailure(false).build();
    private boolean closed;
    private Call pending;
    private synchronized Call begin(long deadline)throws ClosedPairPolicy.Failure{
        if(closed||pending!=null)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.CANCELLED);
        long now=SystemClock.elapsedRealtime();
        ClosedPairPolicy.PUBLIC_QUOTA.requireReady(now);
        long remaining=deadline-now;
        if(remaining<=0||remaining>ClockDiagnosticPolicy.PER_CALL)
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
        pending=client.newCall(new Request.Builder().url(URL)
            .header("Accept","application/json").header("Cache-Control","no-cache, no-store").get().build());
        pending.timeout().timeout(remaining,TimeUnit.MILLISECONDS);
        return pending;
    }
    private synchronized void finish(Call call){if(pending==call)pending=null;}
    private static ClosedPairPolicy.Failure limited(String code,Response r,String msg,long wall){
        return ClosedPairPolicy.rateLimit(code,r.header("Retry-After"),msg,wall,
            r.header("X-RateLimit-Requests-Remain"),r.header("X-RateLimit-Requests-Expire"));
    }
    ClockEvidence.Sample read(long until)throws ClosedPairPolicy.Failure{
        Call call=begin(until);
        long m0=SystemClock.elapsedRealtime(),w0=System.currentTimeMillis();
        try(Response r=call.execute()){
            int status=r.code();
            if(status==418||status==429)throw limited("HTTP "+status,r,null,System.currentTimeMillis());
            if(status!=200)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.HTTP);
            if(!ClockDiagnosticPolicy.freshResponse(status,r.cacheResponse()!=null,r.headers("Age")))
                throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            ResponseBody body=r.body();
            if(body==null||body.contentLength()>8192)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(InputStream in=body.byteStream()){
                byte[] buf=new byte[1024];int n;
                while((n=in.read(buf))!=-1){
                    if(out.size()+n>8192||SystemClock.elapsedRealtime()>=until)
                        throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
                    out.write(buf,0,n);
                }
            }
            long w1=System.currentTimeMillis(),m1=SystemClock.elapsedRealtime();
            if(m1>=until)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
            JSONObject raw=new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
            Object code=raw.get("code");
            if("100410".equals(String.valueOf(code)))throw limited("100410",r,raw.optString("msg",""),w1);
            Object timestamp=raw.getJSONObject("data").get("serverTime");
            if(!ClockDiagnosticPolicy.validTime(code,timestamp))
                throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            ClosedPairPolicy.PUBLIC_QUOTA.observeSuccess(r.header("X-RateLimit-Requests-Remain"),
                r.header("X-RateLimit-Requests-Expire"),m1);
            return new ClockEvidence.Sample(w0,w1,m0,m1,(Long)timestamp);
        }catch(org.json.JSONException e){
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        }catch(IOException e){
            throw new ClosedPairPolicy.Failure(call.isCanceled()?ClosedPairPolicy.Reason.CANCELLED:ClosedPairPolicy.Reason.NETWORK);
        }finally{finish(call);}
    }
    @Override public synchronized void close(){
        if(closed)return;closed=true;
        if(pending!=null)pending.cancel();
        client.connectionPool().evictAll();
        client.dispatcher().executorService().shutdown();
    }
}
