package expo.modules.btclocalanalysis;
public final class NtsInitialMinuteWindowCheck {
    static void check(long got,long expected){if(got!=expected)throw new AssertionError(got+" != "+expected);}
    public static void main(String[] args){
        long b=1798762140000L;
        check(NtsInitialMinuteWindow.delay(b+10000,b+10781,b+10915),0);
        check(NtsInitialMinuteWindow.delay(b+58000,b+58781,b+58915),4000);
        check(NtsInitialMinuteWindow.delay(b+59950,b+60731,b+60865),2050);
        check(NtsInitialMinuteWindow.delay(b+1000,b+1781,b+1915),1000);
        check(NtsInitialMinuteWindow.delay(b+2000,b+2781,b+2915),0);
        check(NtsInitialMinuteWindow.delay(b+36000,b+36000,b+36000),26000);
        check(NtsInitialMinuteWindow.delay(b+10000,b+9950,b+10050),0);
        check(NtsInitialMinuteWindow.delay(b+2000,b+1900,b+2100),100);
        check(NtsInitialMinuteWindow.delay(b+10000,b+10501,b+10200),-1);
        check(NtsInitialMinuteWindow.delay(b+10000,b+17000,b+17100),-1);
        System.out.println("10 initial exact scheduling window controls; no market");
    }
}
