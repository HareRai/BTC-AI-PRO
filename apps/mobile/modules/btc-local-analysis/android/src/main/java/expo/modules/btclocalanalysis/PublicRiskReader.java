package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;
import org.json.JSONObject;
import org.json.JSONException;

/** Fixed official public inputs, no user URL, no credentials, no retry. */
final class PublicRiskReader {
    static final String[] INPUTS={"contracts","premiumIndex","fundingRate"};
    static JSONObject read(String name,long ignored)throws ClosedPairPolicy.Failure {
        return read(name,ignored,null);
    }
    static JSONObject read(String name,long ignored,RollingRequestPacer.Call pacing)throws ClosedPairPolicy.Failure {
        if(!java.util.Arrays.asList(INPUTS).contains(name))
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        ClosedPairPolicy.PUBLIC_QUOTA.requireReady(SystemClock.elapsedRealtime());
        final RollingRequestPacer.Stamp stamp=pacing==null?null:pacing.begin();
        if(pacing!=null)ClosedPairPolicy.PUBLIC_QUOTA.requireReady(SystemClock.elapsedRealtime());
        long requested=stamp==null?System.currentTimeMillis():stamp.wall(),started=stamp==null?SystemClock.elapsedRealtime():stamp.elapsed();
        HttpsURLConnection connection=null;
        try {
            connection=(HttpsURLConnection)new URL("https://open-api.bingx.com/openApi/swap/v2/quote/"+
                name+"?symbol=BTC-USDT"+("fundingRate".equals(name)?"&limit=10":"")).openConnection();
            connection.setConnectTimeout(4000);connection.setReadTimeout(4000);
            connection.setInstanceFollowRedirects(false);connection.setUseCaches(false);
            connection.setRequestProperty("Accept","application/json");
            int status=connection.getResponseCode();
            if(status==418||status==429)throw ClosedPairPolicy.rateLimit("HTTP "+status,connection.getHeaderField("Retry-After"),null,System.currentTimeMillis(),connection.getHeaderField("X-RateLimit-Requests-Remain"),connection.getHeaderField("X-RateLimit-Requests-Expire"));
            if(status!=200)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.HTTP);
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(InputStream in=connection.getInputStream()){
                byte[] chunk=new byte[4096];int n;
                while((n=in.read(chunk))!=-1){
                    if(out.size()+n>524288||SystemClock.elapsedRealtime()-started>10000)
                        throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
                    out.write(chunk,0,n);
                }
            }
            long received=System.currentTimeMillis();
            long receivedElapsed=SystemClock.elapsedRealtime();
            JSONObject raw=new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
            Object code=raw.get("code");
            if("100410".equals(String.valueOf(code)))throw ClosedPairPolicy.rateLimit("100410",connection.getHeaderField("Retry-After"),raw.optString("msg",""),received,connection.getHeaderField("X-RateLimit-Requests-Remain"),connection.getHeaderField("X-RateLimit-Requests-Expire"));
            if(!Integer.valueOf(0).equals(code)||!raw.has("data"))
                throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            ClosedPairPolicy.PUBLIC_QUOTA.observeSuccess(connection.getHeaderField("X-RateLimit-Requests-Remain"),
                connection.getHeaderField("X-RateLimit-Requests-Expire"),SystemClock.elapsedRealtime());
            // Preserve the source payload and both clocks for independent validation.
            if(pacing!=null)pacing.received(stamp,received,receivedElapsed);
            return new JSONObject().put("requested",requested).put("received",received)
                .put("requestedElapsed",started).put("receivedElapsed",receivedElapsed).put("raw",raw);
        } catch(SSLException|JSONException e){
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        } catch(IOException e){
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.NETWORK);
        } finally {if(connection!=null)connection.disconnect();}
    }
}
