package expo.modules.btclocalanalysis;

/** Foreground retry opportunity for an established rolling session or an exactly
 * observed forming-volume incident. The separate incident fence still requires a
 * fresh closed-bar proof before any rolling admission.
 * No retry restores an old socket, worker, page, quote, or decision. The
 * original 95s acquisition is started anew only after the normal owner claim.
 */
final class RollingReconnectPolicy {
    static final long QUIET_MS=300000L, MAX_WAIT_MS=1800000L, WAKE_WINDOW_MS=10000L;
    static final int MAX_RETRIES=3;
    enum Cause { WIRE_ENDED, NETWORK, RATE_LIMIT, QUOTA_WAIT, VOLUME, TERMINAL }
    static Cause cause(ClosedPairPolicy.Reason reason,boolean wireEnded){
        if(reason==ClosedPairPolicy.Reason.NETWORK)return Cause.NETWORK;
        if(reason==ClosedPairPolicy.Reason.RATE_LIMIT)return Cause.RATE_LIMIT;
        if(reason==ClosedPairPolicy.Reason.QUOTA_WAIT)return Cause.QUOTA_WAIT;
        if(reason==ClosedPairPolicy.Reason.CANCELLED&&wireEnded)return Cause.WIRE_ENDED;
        return Cause.TERMINAL;
    }
    static final class Plan{
        final long notBefore;
        final int attempt;
        private boolean consumed;
        Plan(long notBefore,int attempt){this.notBefore=notBefore;this.attempt=attempt;}
        synchronized boolean take(long now,boolean active,long rateWait,long quotaWait){
            if(consumed)return false;
            consumed=true;
            return active&&now>=notBefore&&now-notBefore<=WAKE_WINDOW_MS&&rateWait==0L&&quotaWait==0L;
        }
        synchronized void cancel(){consumed=true;}
    }
    static Plan plan(Cause cause,int used,long now,long rateWait,long quotaWait){
        if(cause==null||cause==Cause.TERMINAL||used<0||used>=MAX_RETRIES||now<0||rateWait<0||quotaWait<0)return null;
        // The minimum quiet time is greater than the rolling 95s request
        // window; each retry is progressively slower. A longer exchange
        // cooldown is honored, never capped down. Very long waits stop.
        long wait=Math.max(QUIET_MS<<used,Math.max(rateWait,quotaWait));
        if(wait>MAX_WAIT_MS||now>Long.MAX_VALUE-wait)return null;
        return new Plan(now+wait,used+1);
    }
    private RollingReconnectPolicy(){}
}
