package expo.modules.btclocalanalysis;

import java.math.BigDecimal;
import java.util.HashMap;
import java.util.Map;

/** Early cancellation hint only; the original Python full recording remains authoritative.
 * A known same-candle decrease is sticky for the lifetime of the socket.
 * No accepted/ready value, no interpolation, no retry, no use in strategy calculation.
 */
public final class FormingVolumeStop {
    private static long step(String period){
        switch(period){
            case "1m":return 60000L;case "5m":return 300000L;
            case "15m":return 900000L;case "30m":return 1800000L;
            case "1h":return 3600000L;case "4h":return 14400000L;
            case "1d":return 86400000L;case "1w":return 604800000L;
            default:return 0L;
        }
    }
    private static final class Sample {
        final long open;final BigDecimal volume;
        Sample(long open,BigDecimal volume){this.open=open;this.volume=volume;}
    }
    private final Map<String,Sample> previous=new HashMap<>();
    private String failure;
    public String failure(){return failure;}
    public void observe(String period,long open,String volume,long received,int frame){
        if(failure!=null||period==null)return;
        long step=step(period);
        if(step==0L||open<1500000000000L||received<open||received-open>=step
            ||Math.floorMod(open-("1w".equals(period)?345600000L:0L),step)!=0
            ||volume==null||volume.length()>128||frame<=0)return;
        // Only inspect bounded official decimal strings. Unsupported or
        // malformed rows are still passed to the authoritative full replay.
        BigDecimal v;
        try{v=new BigDecimal(volume);}catch(NumberFormatException e){return;}
        long exponent=(long)v.precision()-v.scale()-1L;
        if(v.signum()<0||exponent < -30 || exponent > 30)return;
        Sample old=previous.get(period);
        if(old!=null&&old.open==open&&v.compareTo(old.volume)<0){
            failure="第 "+frame+" 条WebSocket消息提前阻断 · "+period+" 同一未收盘K线成交量倒退";
            return;
        }
        previous.put(period,new Sample(open,v));
    }
}
