package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import android.os.Build;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Raw independent clock evidence only. Android network time is not trusted
 * for security or accuracy: the Python reference uses it only to reject
 * disagreement. This obtains no location, credentials or extra network reads. */
final class ClockReferenceEvidence {
    private ClockReferenceEvidence(){}
    static JSONObject networkClock(){
        if(Build.VERSION.SDK_INT<33)return null;
        try{
            long m0=SystemClock.elapsedRealtime(),w0=System.currentTimeMillis();
            long network=SystemClock.currentNetworkTimeClock().millis();
            long w1=System.currentTimeMillis(),m1=SystemClock.elapsedRealtime();
            if(w0<1500000000000L||w1>9999999999999L||w1<w0||network<1500000000000L||
               network>9999999999999L||m0<0||m1<m0||m1-m0>5L||Math.abs((w1-w0)-(m1-m0))>2L)return null;
            // The network sample is within the actual read window, never a
            // fabricated synchronized wall clock. The <=5ms read bounds are
            // much smaller than the auxiliary agreement margin.
            return new JSONObject().put("wall",w0).put("elapsed",m0).put("network",network);
        }catch(Exception unavailable){return null;}
    }
    private static JSONArray samples(List<ClockEvidence.Sample> evidence)throws org.json.JSONException{
        if(evidence==null||evidence.size()<3||evidence.size()>5)return null;
        JSONArray result=new JSONArray();
        for(var s:evidence){
            if(s==null)return null;
            result.put(new JSONObject().put("send",s.send).put("receive",s.receive)
                .put("monoSend",s.monoSend).put("monoReceive",s.monoReceive).put("server",s.server));
        }
        return result;
    }
    static String provisional(long session,List<ClockEvidence.Sample> pre,JSONObject network){
        return serialize(session,0,pre,null,network,null);
    }
    static String complete(long session,int attempts,CaptureBracketSession.FullReferenceSamples samples,
            JSONObject before,JSONObject after){
        if(samples==null||attempts!=19)return null;
        return serialize(session,attempts,samples.pre,samples.post,before,after);
    }
    private static String serialize(long session,int attempts,List<ClockEvidence.Sample> pre,
            List<ClockEvidence.Sample> post,JSONObject before,JSONObject after){
        if(session<=0||before==null||attempts!=0&&attempts!=19||attempts==19&&after==null)return null;
        try{
            var a=samples(pre);var b=attempts==0?new JSONArray():samples(post);
            if(a==null||b==null)return null;
            var networks=new JSONArray().put(before);if(after!=null)networks.put(after);
            String output=new JSONObject().put("session",session).put("attempts",attempts)
                .put("pre",a).put("post",b).put("network",networks).toString();
            return output.length()<=8192?output:null;
        }catch(Exception invalid){return null;}
    }
}
