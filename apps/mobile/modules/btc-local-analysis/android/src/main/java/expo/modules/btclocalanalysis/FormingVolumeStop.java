package expo.modules.btclocalanalysis;

import java.math.BigDecimal;
import java.util.HashMap;
import java.util.Map;

/** Early cancellation hint only; the original Python full recording remains authoritative.
 * A known same-candle decrease is sticky for the lifetime of the socket.
 * No accepted/ready value, no interpolation, no retry, no use in strategy calculation.
 */
public final class FormingVolumeStop {
    static long step(String period){
        if(period==null)return 0L;
        switch(period){
            case "1m":return 60000L;case "5m":return 300000L;
            case "15m":return 900000L;case "30m":return 1800000L;
            case "1h":return 3600000L;case "4h":return 14400000L;
            case "1d":return 86400000L;case "1w":return 604800000L;
            default:return 0L;
        }
    }
    private static final class Sample {
        final long open,received;final int frame;final BigDecimal volume;
        Sample(long open,BigDecimal volume,long received,int frame){
            this.open=open;this.volume=volume;this.received=received;this.frame=frame;
        }
    }
    /** Immutable, bounded public-field diagnostic, not accepted market evidence.
     * The receive timestamps and frame numbers are local observations, not an
     * upstream sequence or a proof of why the volume decreased.
     */
    public static final class Regression {
        private final String period;private final Sample previous,current;
        private Regression(String period,Sample previous,Sample current){
            this.period=period;this.previous=previous;this.current=current;
        }
        public long affectedMinuteOpen(){return "1m".equals(period)?current.open:0L;}
        public String affectedPeriod(){return period;}
        public long affectedOpen(){return current.open;}
        public long receivedWall(){return current.received;}
        public String receipt(){
            return "BTC-USDT/"+period+" 开盘T="+current.open
                +"\n前帧 #"+previous.frame+" 接收ms="+previous.received+" v="+previous.volume.toString()
                +"\n异常帧 #"+current.frame+" 接收ms="+current.received+" v="+current.volume.toString();
        }
    }
    private final Map<String,Sample> previous=new HashMap<>();
    private String failure;private Regression regression;
    public String failure(){return failure;}
    public Regression regression(){return regression;}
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
        Sample current=new Sample(open,v,received,frame);
        if(old!=null&&old.open==open&&v.compareTo(old.volume)<0){
            regression=new Regression(period,old,current);
            failure="第 "+frame+" 条WebSocket消息提前阻断 · "+period+" 同一未收盘K线成交量倒退";
            return;
        }
        previous.put(period,current);
    }
}
