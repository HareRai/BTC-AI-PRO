package expo.modules.btclocalanalysis;
/** Research-only new epoch plan. No reuse of old fixed interval or wire
 * retry path. The original normal claim, quota, volume and rate checks still
 * apply; a rejected source is never declared current or ready. */
final class NtsSourceTurnoverPolicy {
    enum Kind { PLANNED_RETIREMENT, ACTUAL_FIXED_ESCAPE }
    static final class Plan {
        final long notBefore;private boolean consumed;
        Plan(long n){notBefore=n;}
        synchronized boolean take(long now,boolean active,long rate,long quota){
            if(consumed)return false;consumed=true;
            return active&&now>=notBefore&&now-notBefore<=RollingReconnectPolicy.WAKE_WINDOW_MS&&rate==0L&&quota==0L;
        }
    }
    static Plan plan(Kind kind,int used,long now,long rate,long quota,boolean sourceJoined,boolean readerJoined,boolean workerRevoked,boolean uiCleared,boolean ownerReleased,boolean networkUnchanged){
        if(kind==null||used!=0||now<0||rate<0||quota<0||!sourceJoined||!readerJoined||!workerRevoked||!uiCleared||!ownerReleased||!networkUnchanged)return null;
        long wait=Math.max(RollingReconnectPolicy.QUIET_MS,Math.max(rate,quota));
        if(wait>RollingReconnectPolicy.MAX_WAIT_MS||now>Long.MAX_VALUE-wait)return null;
        return new Plan(now+wait);
    }
    private NtsSourceTurnoverPolicy(){}
}
