package expo.modules.btclocalanalysis;

/** At most one separate foreground diagnostic after a known volume regression.
 * Never resumes or repairs an invalid recording. No requests are made by this
 * class. The next attempt must claim the normal owner and rebuild every input.
 */
public final class LiveRecoveryWindow {
    public static final long QUIET_MS=300000L;
    public static final long WAKE_WINDOW_MS=30000L;
    public final long notBefore;
    public final int firstAttempts;
    public final String firstFailure;
    private boolean consumed;
    private LiveRecoveryWindow(long notBefore,int firstAttempts,String firstFailure){
        this.notBefore=notBefore;this.firstAttempts=firstAttempts;this.firstFailure=firstFailure;
    }
    public static LiveRecoveryWindow plan(boolean alreadyRetried,boolean privateProfile,
            boolean knownVolumeCause,boolean captured,long finished,int firstAttempts,String firstFailure){
        if(alreadyRetried||privateProfile||!knownVolumeCause||captured||finished<0
            ||finished>Long.MAX_VALUE-QUIET_MS-WAKE_WINDOW_MS||firstAttempts<0||firstAttempts>21||firstFailure==null||firstFailure.isEmpty()||firstFailure.length()>120)return null;
        return new LiveRecoveryWindow(finished+QUIET_MS,firstAttempts,firstFailure);
    }
    // A stale callback, rate limit, depleted quota, or cancellation consumes
    // this one-shot opportunity without network activity; no polling/requeue.
    public synchronized boolean take(long now,boolean active,long rateWait,long quotaWait){
        if(consumed)return false;
        consumed=true;
        return active&&now>=notBefore&&now<=notBefore+WAKE_WINDOW_MS&&rateWait==0L&&quotaWait==0L;
    }
    public synchronized void cancel(){consumed=true;}
}
