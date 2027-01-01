package expo.modules.btclocalanalysis;

/** Scheduling only: before the original initial 1m pair is anchored.
 * All raw and independent positions must share one open minute with the
 * original rolling pair's 2s settlement / 24s response reserve. No read,
 * clock adjustment, retry, or change to original gate/deadline. */
final class NtsInitialMinuteWindow {
    private static final long MINUTE=60000L, SETTLE=2000L, RESERVE=24000L;
    private static boolean valid(long wall,long low,long high){
        return wall>=1500000000000L&&wall<=9999999999999L&&low>=1500000000000L&&high<=9999999999999L&&
                low<=high&&low>=wall-5000L&&high<=wall+5000L;
    }
    /** Initial market acquisition starts near the beginning of a minute,
     * before the 95s budget and before any socket/REST. The original 17
     * earlier reads consume ~60s at mandatory 3.5s spacing; schedule the
     * last pair away from the observed recurring late-minute conflict.
     * This is conservative scheduling, not an admission guarantee. */
    static long openingDelay(long wall,long low,long high) {
        if(!valid(wall,low,high))return -1L;
        long earliest=Math.min(wall,low),latest=Math.max(wall,high);
        long open=Math.floorDiv(latest,MINUTE)*MINUTE;
        if(earliest<open+SETTLE)return open+SETTLE-earliest;
        if(latest-open>22000L)return open+MINUTE+SETTLE-earliest;
        return 0L;
    }
    static long delay(long wall,long low,long high) {
        if(!valid(wall,low,high))return -1L;
        long earliest=Math.min(wall,low),latest=Math.max(wall,high);
        long open=Math.floorDiv(latest,MINUTE)*MINUTE;
        if(earliest<open+SETTLE)return open+SETTLE-earliest;
        if(open+MINUTE-latest<=RESERVE)return open+MINUTE+SETTLE-earliest;
        return 0L;
    }
}
