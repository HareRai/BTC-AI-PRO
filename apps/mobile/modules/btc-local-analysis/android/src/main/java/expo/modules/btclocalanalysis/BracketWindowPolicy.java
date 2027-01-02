package expo.modules.btclocalanalysis;

import java.util.function.BooleanSupplier;

/** Scheduling research only: protects original 95s market deadline by reserving
 * pre-collection time before opening the socket. No requests during the wait.
 * Clock bounds here are handset scheduling hints, never exchange time evidence.
 */
final class BracketWindowPolicy {
    static final long PERIOD=300000L,SETTLE=2000L,PRE=30000L,GAP=3500L,MARKET=95000L;
    // Additional scheduling margin, not a relaxation of data timestamps.
    static final long RESERVE=PRE+GAP+MARKET,MAX_WAIT=RESERVE+SETTLE;
    static long waitMillis(long wall){
        if(wall<1500000000000L||wall>9999999999999L)return -1L;
        long phase=Math.floorMod(wall,PERIOD);
        if(phase<SETTLE)return SETTLE-phase;
        if(PERIOD-phase<=RESERVE)return PERIOD-phase+SETTLE;
        return 0L;
    }
    static boolean await(CaptureBracketSession.Clock clock,BooleanSupplier active,BooleanSupplier quota)throws InterruptedException{
        if(clock==null||active==null||quota==null)return false;
        long w0=clock.wall(),m0=clock.elapsed(),limit=waitMillis(w0);
        if(m0<0||limit<0||limit>MAX_WAIT||m0>Long.MAX_VALUE-MAX_WAIT-500L)return false;
        int iterations=0;
        while(active.getAsBoolean()&&quota.getAsBoolean()){
            long wall=clock.wall(),m=clock.elapsed(),spent=m-m0;
            if(m<m0||spent>limit+500L||Math.abs((wall-w0)-spent)>10L)return false;
            long remaining=waitMillis(wall);
            if(remaining<0||remaining>MAX_WAIT)return false;
            if(remaining==0)return true;
            // Real elapsed clock normally advances; independent iteration cap
            // also refuses a stalled fake clock instead of waiting forever.
            if(++iterations>600)return false;
            clock.sleep(Math.min(250L,remaining));
        }
        return false;
    }
}
