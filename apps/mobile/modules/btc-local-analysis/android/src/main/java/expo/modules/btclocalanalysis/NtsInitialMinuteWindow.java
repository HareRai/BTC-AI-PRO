package expo.modules.btclocalanalysis;

/** Scheduling only: before the original initial 1m pair is anchored.
 * All raw and independent positions must share one open minute with the
 * original rolling pair's 2s settlement / 24s response reserve. No read,
 * clock adjustment, retry, or change to original gate/deadline. */
final class NtsInitialMinuteWindow {
    private static final long MINUTE=60000L, SETTLE=2000L, RESERVE=24000L;
    static long delay(long wall,long low,long high) {
        if(wall<1500000000000L||wall>9999999999999L||low<1500000000000L||high>9999999999999L||
                low>high||low<wall-5000L||high>wall+5000L)return -1L;
        long earliest=Math.min(wall,low),latest=Math.max(wall,high);
        long open=Math.floorDiv(latest,MINUTE)*MINUTE;
        if(earliest<open+SETTLE)return open+SETTLE-earliest;
        if(open+MINUTE-latest<=RESERVE)return open+MINUTE+SETTLE-earliest;
        return 0L;
    }
}
