package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;
import org.json.JSONArray;

/** Same bounded public REST reader used by the standalone candle lab. */
public final class ClosedBarReader {
    private static final String KLINES = "https://open-api.bingx.com/openApi/swap/v3/quote/klines?symbol=BTC-USDT";
    public static JSONObject readCandles(String period,long end) throws Exception {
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

}
