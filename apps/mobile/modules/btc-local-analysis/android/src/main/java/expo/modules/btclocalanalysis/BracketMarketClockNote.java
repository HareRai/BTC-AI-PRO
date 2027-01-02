package expo.modules.btclocalanalysis;

import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Diagnostic only. The original native and WebView validators remain the
 * authorities for market content. No price, order, or admission is returned. */
final class BracketMarketClockNote {
    private static final String[] PERIOD={"1w","1d","4h","1h","30m","15m","5m","1m"};
    private static final long[] STEP={604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L,60000L};
    private static boolean integer(Object x){return x instanceof Long||x instanceof Integer;}
    static String describe(CaptureClockBracket.Result proof,LiveFrameBuffer.Snapshot snapshot,List<RestClockLedger.Entry> rest){
        if(proof==null||proof.endBounds==null||snapshot==null||rest==null)return "缺少本次条件时间证据，不作归因。";
        int known=0,past=0,uncertain=0,future=0,malformed=0,boundary=0;
        long latest=-1;
        for(LiveFrameBuffer.Frame f:snapshot.frames){
            if(!f.raw.startsWith("{"))continue;
            try{
                JSONObject message=new JSONObject(f.raw);String type=message.optString("dataType","");
                boolean trade="BTC-USDT@trade".equals(type);
                boolean candle=false;
                for(String p:PERIOD)candle|=("BTC-USDT@kline_"+p).equals(type);
                if(!trade&&!candle)continue;
                Object payload=message.opt("data");
                if(!Integer.valueOf(0).equals(message.opt("code"))||!(payload instanceof JSONArray)){malformed++;continue;}
                var interval=proof.at(new CaptureClockBracket.Point(f.wall,f.elapsed));
                if(interval==null){malformed++;continue;}
                JSONArray rows=(JSONArray)payload;
                for(int i=0;i<rows.length();i++){
                    JSONObject row=rows.optJSONObject(i);
                    if(row==null||!integer(row.opt("T"))||!(trade?"BTC-USDT".equals(row.opt("s")):"BTC-USDT".equals(message.opt("s")))){
                        malformed++;continue;
                    }
                    long time=((Number)row.opt("T")).longValue();
                    if(time<1500000000000L||time>9999999999999L){malformed++;continue;}
                    known++;
                    if(interval.past(time))past++;
                    else if(time<=interval.hi)uncertain++;
                    else future++;
                    if(trade)latest=Math.max(latest,time);
                }
            }catch(Exception malformedFrame){malformed++;}
        }
        for(RestClockLedger.Entry entry:rest){
            int period=-1;
            for(int i=0;i<PERIOD.length;i++)if(PERIOD[i].equals(entry.label))period=i;
            if(period<0)continue;
            if(!integer(entry.closedEnd)||!integer(entry.requested)||!integer(entry.received)||
                !integer(entry.requestedElapsed)||!integer(entry.receivedElapsed)){malformed++;continue;}
            long end=((Number)entry.closedEnd).longValue(),phase=period==0?345600000L:0L;
            var a=proof.at(new CaptureClockBracket.Point(((Number)entry.requested).longValue(),((Number)entry.requestedElapsed).longValue()));
            var b=proof.at(new CaptureClockBracket.Point(((Number)entry.received).longValue(),((Number)entry.receivedElapsed).longValue()));
            if(a!=null&&a.boundary(STEP[period],phase,end))boundary++;
            if(b!=null&&b.boundary(STEP[period],phase,end))boundary++;
            if(proof.endBounds.boundary(STEP[period],phase,end))boundary++;
        }
        String quote=latest<0?"末次成交时点缺失":("末次成交条件年龄 ["+(proof.endBounds.lo-latest)+", "+(proof.endBounds.hi-latest)+"]ms");
        return "行情时间诊断：已分类 "+known+" 条 · 确定非未来 "+past+" · 不确定 "+uncertain+" · 条件未来 "+future+
            " · 格式异常 "+malformed+" · 收盘边界 "+boundary+"/48 · "+quote+"。仅诊断，原行情门结果不变。";
    }
}
