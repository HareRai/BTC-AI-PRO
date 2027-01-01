package expo.modules.btclocalanalysis;
import java.util.*;
/** Scheduling research only. No readiness or new REST request authority.
 * Keep exactly the original worker's required read set. Use a known current
 * smaller closed period during the original independent 4h floor wait. The
 * unchanged reader alone still enforces every finality/pace/risk rule. */
final class NtsSettlementRefreshOrder {
    private static final long FOUR=14400000L;
    private static final Map<String,Long> OTHER=new HashMap<>();
    static{OTHER.put("period:1h",3600000L);OTHER.put("period:30m",1800000L);OTHER.put("period:15m",900000L);OTHER.put("period:5m",300000L);OTHER.put("period:1m",60000L);}
    static List<String> order(List<String> names,long wall,long low,long high){
        if(names==null||names.size()<2||!"period:4h".equals(names.get(0))||wall<=0||low<=0||high<low)return names;
        long end=Math.floorDiv(wall,FOUR)*FOUR;
        if(Math.floorDiv(low,FOUR)*FOUR!=end||Math.floorDiv(high,FOUR)*FOUR!=end||
            NtsFourHourSettlement.waitRemaining(wall,low,end,NtsFourHourSettlement.MIN)<=0L)return names;
        // Choose only the first other ORIGINAL requested period that closes
        // at the exact same natural boundary across raw and both endpoints.
        // No risk read is newly requested and no period can be omitted.
        for(int i=1;i<names.size();i++){
            Long duration=OTHER.get(names.get(i));if(duration==null)continue;
            if(Math.floorDiv(wall,duration)*duration!=end||Math.floorDiv(low,duration)*duration!=end||Math.floorDiv(high,duration)*duration!=end)continue;
            ArrayList<String> copy=new ArrayList<>(names);copy.add(0,copy.remove(i));return copy;
        }
        return names;
    }
    private NtsSettlementRefreshOrder(){}
}
