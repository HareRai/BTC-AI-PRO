package expo.modules.btclocalanalysis;

/** Additional reject-only scheduling for the isolated authenticated path.
 * Actual 4h +9/+12.5s pair disagreed on just-closed bar. The proposed 22s
 * minimum is not a finality assertion: original independent pair must
 * still agree. Never changes ordinary reader, pacing, quota or deadline.
 */
final class NtsFourHourSettlement {
    static final long MIN=22000L;
    static long floor(boolean independentlyTimed,long step,long offset,long original){
        return independentlyTimed&&step==14400000L&&offset==0L?Math.max(original,MIN):original;
    }
    static long waitRemaining(long raw,long certifiedLower,long end,long floor){
        return Math.max(0L,Math.max(floor-(raw-end),floor-(certifiedLower-end)));
    }
    private NtsFourHourSettlement(){}
}
