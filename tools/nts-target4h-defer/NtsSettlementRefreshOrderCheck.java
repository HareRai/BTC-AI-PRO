package expo.modules.btclocalanalysis;
import java.util.*;
/** Synthetic only. Exact required-set retention and no floor change. */
public final class NtsSettlementRefreshOrderCheck {
    private static final long T=1798819200000L;
    private static void need(boolean x,String why){if(!x)throw new AssertionError(why);}
    public static void main(String[] args){
        List<String> a=Arrays.asList("period:4h","period:1h","period:30m","period:15m","period:5m","risk:premiumIndex");
        List<String> b=NtsSettlementRefreshOrder.order(a,T+6000L,T+5900L,T+6100L);
        need(b.equals(Arrays.asList("period:1h","period:4h","period:30m","period:15m","period:5m","risk:premiumIndex")),"original next pair during wait");
        need(new HashSet<>(a).equals(new HashSet<>(b))&&a.size()==b.size()&&a.get(0).equals("period:4h"),"no omitted or mutated needs");
        need(NtsSettlementRefreshOrder.order(a,T+22001L,T+22000L,T+22080L)==a,"exact original floor reached");
        need(NtsSettlementRefreshOrder.order(a,T+22001L,T+21999L,T+22100L).get(0).equals("period:1h"),"lower endpoint still waiting");
        need(NtsSettlementRefreshOrder.order(a,T+10L,T-10L,T+100L)==a,"straddled boundary not reordered");
        List<String> c=Arrays.asList("period:4h","risk:premiumIndex");need(NtsSettlementRefreshOrder.order(c,T+6000L,T+5900L,T+6100L)==c,"no invented period");
        c=Arrays.asList("period:1m","period:4h","period:1h");need(NtsSettlementRefreshOrder.order(c,T+6000L,T+5900L,T+6100L)==c,"ordinary order remains");
        need(NtsFourHourSettlement.MIN==22000L,"original floor constant");
        System.out.println("SYNTHETIC_SETTLEMENT_ORDER_PASS exact set and floor unchanged; no market");
    }
}
