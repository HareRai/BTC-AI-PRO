package expo.modules.btclocalanalysis;
final class NtsFourHourSettlementCheck {
    private static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] argv){
        for(long s:new long[]{60000,300000,900000,1800000,3600000,14400000,86400000,604800000}){
            check(NtsFourHourSettlement.floor(false,s,0,0)==0);
            check(NtsFourHourSettlement.floor(true,s,0,0)==(s==14400000?22000:0));
        }
        check(NtsFourHourSettlement.floor(true,14400000,0,25000)==25000);
        check(NtsFourHourSettlement.floor(true,14400000,1,0)==0);
        check(NtsFourHourSettlement.waitRemaining(9004,9520,0,22000)==12996);
        check(NtsFourHourSettlement.waitRemaining(22000,21999,0,22000)==1);
        check(NtsFourHourSettlement.waitRemaining(21999,22000,0,22000)==1);
        check(NtsFourHourSettlement.waitRemaining(22000,22000,0,22000)==0);
        System.out.println("22 local synthetic settlement-floor checks passed, no actual stability claim");
    }
}
