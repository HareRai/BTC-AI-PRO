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
    public final FormingVolumeStop.Regression firstRegression;
    private boolean consumed;
    private LiveRecoveryWindow(long notBefore,int firstAttempts,String firstFailure,
            FormingVolumeStop.Regression firstRegression){
        this.notBefore=notBefore;this.firstAttempts=firstAttempts;this.firstFailure=firstFailure;
        this.firstRegression=firstRegression;
    }
    public static LiveRecoveryWindow plan(boolean alreadyRetried,boolean privateProfile,
            boolean knownVolumeCause,boolean captured,long finished,int firstAttempts,String firstFailure){
        return plan(alreadyRetried,privateProfile,knownVolumeCause,captured,finished,firstAttempts,firstFailure,null);
    }
    public static LiveRecoveryWindow plan(boolean alreadyRetried,boolean privateProfile,
            boolean knownVolumeCause,boolean captured,long finished,int firstAttempts,String firstFailure,
            FormingVolumeStop.Regression firstRegression){
        if(alreadyRetried||privateProfile||!knownVolumeCause||captured||finished<0
            ||finished>Long.MAX_VALUE-QUIET_MS-WAKE_WINDOW_MS||firstAttempts<0||firstAttempts>21||firstFailure==null||firstFailure.isEmpty()||firstFailure.length()>120)return null;
        return new LiveRecoveryWindow(finished+QUIET_MS,firstAttempts,firstFailure,firstRegression);
    }
    /** Full clock diagnostics may recover only independently verified 1m
     * history, never start a second WS/live or clock-bracket attempt. */
    public static LiveRecoveryWindow planForMode(boolean bracketMode,boolean alreadyRetried,
            boolean privateProfile,boolean knownVolumeCause,boolean captured,long finished,
            int firstAttempts,String firstFailure,FormingVolumeStop.Regression regression){
        LiveRecoveryWindow candidate=plan(alreadyRetried,privateProfile,knownVolumeCause,captured,
            finished,firstAttempts,firstFailure,regression);
        if(candidate==null)return null;
        return !bracketMode||candidate.historicalOnly()?candidate:null;
    }
    // For the independently researched 1m case, the sole automatic attempt
    // is a fresh closed-history read, never a second live admission claim.
    // Other periods retain their existing, strict one-shot live diagnostic.
    public boolean historicalOnly(){return firstRegression!=null&&firstRegression.affectedMinuteOpen()>0L;}
    public boolean historyWallAllowed(long wall){
        if(!historicalOnly())return false;
        long open=firstRegression.affectedMinuteOpen(),received=firstRegression.receivedWall();
        return received>=open&&received-open<60000L&&wall>=received&&wall-received>=QUIET_MS;
    }
    // Display only. Carries no socket, raw frame, risk input or ready value.
    public String firstDiagnostic(){
        return firstRegression==null?"":"\n第1轮成交量证据（本机接收）\n"+firstRegression.receipt();
    }
    // Prefer an observed transport failure only when the acquisition did
    // not obtain a complete recording and had no more specific read error.
    // In particular a cancelled risk read carries its endpoint name in the UI
    // reason, so comparing just the display string loses its typed cause.
    public static boolean shouldPreferTransportFailure(String reason,boolean captured,
            ClosedPairPolicy.Reason publicRiskFailure){
        if(captured)return false;
        if(publicRiskFailure!=null)return publicRiskFailure==ClosedPairPolicy.Reason.CANCELLED;
        return "实时连接或证据未就绪".equals(reason)||"九频道或心跳未确认".equals(reason)
            ||"实时会话中断或采集超时".equals(reason)||"读取已取消".equals(reason)
            ||"初始实时会话已失效".equals(reason);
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
