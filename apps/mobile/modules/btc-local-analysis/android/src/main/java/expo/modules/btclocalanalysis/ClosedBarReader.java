package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.IOException;
import javax.net.ssl.SSLException;
import org.json.JSONException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;
import org.json.JSONArray;

/** Same bounded public REST reader used by the standalone candle lab. */
public final class ClosedBarReader {
    private static final String KLINES = "https://open-api.bingx.com/openApi/swap/v3/quote/klines?symbol=BTC-USDT";
    public static JSONObject readCandles(String period,long end) throws ClosedPairPolicy.Failure {
        return readCandles(period,end,null);
    }
    static JSONObject readCandles(String period,long end,RollingRequestPacer.Call pacing) throws ClosedPairPolicy.Failure {
        ClosedPairPolicy.PUBLIC_QUOTA.requireReady(SystemClock.elapsedRealtime());
        final RollingRequestPacer.Stamp stamp=pacing==null?null:pacing.begin();
        if(pacing!=null)ClosedPairPolicy.PUBLIC_QUOTA.requireReady(SystemClock.elapsedRealtime());
        final long requested = stamp==null?System.currentTimeMillis():stamp.wall();
        final long started = stamp==null?SystemClock.elapsedRealtime():stamp.elapsed();
        if(stamp!=null){
            // This shared reader is also built by the standalone Java 8 lab.
            long step;
            switch(period){
                case "1m": step=60000L; break;
                case "5m": step=300000L; break;
                case "15m": step=900000L; break;
                case "30m": step=1800000L; break;
                case "1h": step=3600000L; break;
                case "4h": step=14400000L; break;
                case "1d": step=86400000L; break;
                case "1w": step=604800000L; break;
                default: throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            }
            long offset="1w".equals(period)?345600000L:0L;
            if(Math.floorDiv(requested-offset,step)*step+offset!=end)
                throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.BOUNDARY);
        }
        HttpsURLConnection connection = null;
        try {
            connection = (HttpsURLConnection)new URL(
                KLINES + "&interval=" + period + "&limit=500&endTime=" + (end-1)).openConnection();
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(4000);
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setRequestProperty("Accept","application/json");
            int code=connection.getResponseCode();
            if(code==418||code==429) throw ClosedPairPolicy.rateLimit("HTTP "+code,connection.getHeaderField("Retry-After"),null,System.currentTimeMillis(),connection.getHeaderField("X-RateLimit-Requests-Remain"),connection.getHeaderField("X-RateLimit-Requests-Expire"));
            if(code>=500&&code<=599) throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.NETWORK);
            if(code!=200) throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.HTTP);
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            try (InputStream in = connection.getInputStream()) {
                byte[] chunk = new byte[4096];
                int n;
                while ((n = in.read(chunk)) != -1) {
                    if (bytes.size() + n > 262144 || SystemClock.elapsedRealtime() - started > 10000L)
                        throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
                    bytes.write(chunk,0,n);
                }
            }
            long received = System.currentTimeMillis();
            long receivedElapsed = SystemClock.elapsedRealtime();
            JSONObject o = new JSONObject(new String(bytes.toByteArray(),StandardCharsets.UTF_8));
            if ("100410".equals(String.valueOf(o.get("code")))) throw ClosedPairPolicy.rateLimit("100410",connection.getHeaderField("Retry-After"),o.optString("msg",""),received,connection.getHeaderField("X-RateLimit-Requests-Remain"),connection.getHeaderField("X-RateLimit-Requests-Expire"));
            if (!"0".equals(String.valueOf(o.get("code")))) throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            JSONArray list = o.getJSONArray("data");
            if (list.length() == 0 || list.length() > 500) throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            ClosedPairPolicy.PUBLIC_QUOTA.observeSuccess(connection.getHeaderField("X-RateLimit-Requests-Remain"),
                connection.getHeaderField("X-RateLimit-Requests-Expire"),SystemClock.elapsedRealtime());
            if(pacing!=null)pacing.received(stamp,received,receivedElapsed);
            return new JSONObject().put("requested",requested).put("received",received)
                .put("requestedElapsed",started).put("receivedElapsed",receivedElapsed)
                .put("end",end).put("rows",list);
        } catch(SSLException | JSONException invalid) {
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        } catch(IOException network) {
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.NETWORK);
        } finally { if(connection!=null)connection.disconnect(); }
    }

}
