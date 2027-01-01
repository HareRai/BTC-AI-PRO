package expo.modules.btclocalanalysis;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/** Native UI-only bounded original explanation. No market/current grant,
 * strategy ticket, trade price, risk input, journal write or publication.
 * Private worker must already be bound to the actual foreground owner.
 */
final class NtsForegroundFrozenView {
    private static final Set<String> FIELDS=new HashSet<>(Arrays.asList(
        "analysis_interval","decision_interval","minute","reason","periods","families","publish","current","ready"));
    private static final String[] PERIODS={"1m","5m","15m","30m","1h","4h","1d","1w"};
    private static final String[] FAMILIES={"趋势跟随","趋势回调","结构突破","震荡区间","假突破反转","多周期共振"};
    private static final Set<String> REASONS=new HashSet<>(Arrays.asList(
        "关键周期冲突","行情或结构变化","无合格候选或风控拒绝","独立风控验证未通过","候选通过独立校验，尚未发布",
        "1m 极端波动","5m 极端波动","15m 极端波动","30m 极端波动","1h 极端波动","4h 极端波动","1d 极端波动","1w 极端波动"));
    private static long exactLong(Object x) {
        if(!(x instanceof Integer||x instanceof Long))throw new IllegalArgumentException("noninteger");
        return ((Number)x).longValue();
    }
    private static boolean interval(JSONArray a,long[] actual,long minute)throws Exception {
        if(a==null||a.length()!=2||actual==null||actual.length!=2)return false;
        long l=exactLong(a.get(0)),h=exactLong(a.get(1));
        return l>0&&l<=h&&l==actual[0]&&h==actual[1]&&Math.floorDiv(l,60000L)==minute&&Math.floorDiv(h,60000L)==minute;
    }
    private static boolean exactFields(JSONObject v) {
        if(v.length()!=FIELDS.size())return false;
        for(String name:FIELDS)if(!v.has(name))return false;
        return true;
    }
    static String render(JSONObject v,long minute,long[] actualPrepare,long[] actualFinal) {
        try{
            if(v==null||minute<=0||!exactFields(v)||!Boolean.FALSE.equals(v.opt("current"))||
                !Boolean.FALSE.equals(v.opt("publish"))||!Boolean.FALSE.equals(v.opt("ready"))||
                exactLong(v.get("minute"))!=minute||!interval(v.getJSONArray("analysis_interval"),actualPrepare,minute)||
                !interval(v.getJSONArray("decision_interval"),actualFinal,minute))return null;
            if(actualFinal[0]<actualPrepare[0]||actualFinal[1]<actualPrepare[1]||
                actualFinal[1]-actualPrepare[0]>8000L)return null;
            String reason=v.getString("reason");
            // This UI path is exclusively WITHHELD; candidate data never reaches it.
            if(!REASONS.contains(reason)||"候选通过独立校验，尚未发布".equals(reason))return null;
            JSONArray p=v.getJSONArray("periods"),f=v.getJSONArray("families");
            if(p.length()!=8||f.length()!=6)return null;
            StringBuilder out=new StringBuilder("双端一致的收盘分析快照（非实时策略单）\n").append(reason).append("\n");
            for(int i=0;i<p.length();i++){
                long n=exactLong(p.get(i));if(n< -1||n>1)return null;
                if(i>0)out.append(" · ");out.append(PERIODS[i]).append(n<0?"偏空":n>0?"偏多":"中性");
            }
            out.append("\n六类策略原分析：");
            for(int i=0;i<f.length();i++){long n=exactLong(f.get(i));if(n<0||n>2)return null;
                if(i>0)out.append(" · ");out.append(FAMILIES[i]).append(n==0?"未评估":n==1?"发现条件":"未发现条件");}
            out.append("\n核验时间区间 ").append(actualFinal[0]).append("–").append(actualFinal[1]).append(" ms；未发布策略。");
            return out.toString();
        }catch(Exception invalid){return null;}
    }
}
