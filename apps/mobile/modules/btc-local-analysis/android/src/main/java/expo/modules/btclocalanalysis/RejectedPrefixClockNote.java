package expo.modules.btclocalanalysis;
import java.util.List;
import java.util.regex.Pattern;

/** Exact earlier denial receipt, not a price parser, alternate market gate or
 * authorization. Contains only time coordinates from the same immutable prefix. */
final class RejectedPrefixClockNote {
    private static final Pattern FUTURE_OPEN=Pattern.compile(
        "^第 ([1-9][0-9]{0,3}) 条WebSocket消息核验失败 · K线时间不在周期边界或晚于接收时间 · (1m|5m|15m|30m|1h|4h|1d|1w) 开盘([0-9]{13}) 接收([0-9]{13}) 周期偏0ms 超前([1-9][0-9]{0,3})ms$");
    final int frameIndex;
    final long event;
    final CaptureClockBracket.Point receipt;
    private RejectedPrefixClockNote(int index,long event,CaptureClockBracket.Point receipt){
        this.frameIndex=index;this.event=event;this.receipt=receipt;
    }
    static RejectedPrefixClockNote bind(String reason,List<CaptureClockBracket.Point> exactPrefix){
        if(reason==null||reason.length()>120||exactPrefix==null||exactPrefix.isEmpty()||exactPrefix.size()>4096)return null;
        var m=FUTURE_OPEN.matcher(reason);if(!m.matches())return null;
        int i=Integer.parseInt(m.group(1));if(i>exactPrefix.size())return null;
        long step=switch(m.group(2)){
            case "1m"->60000L;case "5m"->300000L;case "15m"->900000L;case "30m"->1800000L;
            case "1h"->3600000L;case "4h"->14400000L;case "1d"->86400000L;case "1w"->604800000L;default->0L;
        };
        long phase="1w".equals(m.group(2))?345600000L:0L;
        long event=Long.parseLong(m.group(3)),wall=Long.parseLong(m.group(4)),ahead=Long.parseLong(m.group(5));
        var point=exactPrefix.get(i-1);
        if(point==null||point.wall!=wall||event<1500000000000L||wall<1500000000000L||ahead>5000L||
            Math.floorMod(event-phase,step)!=0||event-wall!=ahead)return null;
        return new RejectedPrefixClockNote(i,event,point);
    }
    String describe(CaptureClockBracket.RejectedPrefix proof){
        if(proof==null||!proof.valid())return "前检拒绝：部分时钟证据不足，原行情拒绝保持有效。";
        var q=proof.atRejected(receipt);
        if(q==null)return "前检拒绝：原拒绝帧收发时点未获绑定，原行情拒绝保持有效。";
        long ageLo=q.lo-event,ageHi=q.hi-event;
        String classification=event<=q.lo?"条件非未来":event>q.hi?"条件未来":"条件时间不确定";
        return "部分时钟证据（REST 0/19，绝非完整行情准入） · 第 "+frameIndex+" 条原拒绝帧 · "+
            classification+" · 事件条件年龄 ["+ageLo+", "+ageHi+"]ms · 接口相对墙钟条件区间 ["+
            (q.lo-receipt.wall)+", "+(q.hi-receipt.wall)+"]ms；原行情拒绝保持有效，不发布。";
    }
}
