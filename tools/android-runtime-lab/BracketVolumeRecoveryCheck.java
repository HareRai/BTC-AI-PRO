package expo.modules.btclocalanalysis;

/** Synthetic one-shot planner and cancellation proof, never touches networking. */
public final class BracketVolumeRecoveryCheck {
    private static final long W=1800000000000L,M=10000L;
    private static int checks;
    private static void check(boolean ok,String name){if(!ok)throw new AssertionError(name);checks++;}
    private static FormingVolumeStop.Regression regression(String period){
        FormingVolumeStop stop=new FormingVolumeStop();
        stop.observe(period,W,"20.1",W+2000,10);
        stop.observe(period,W,"20.0",W+3000,11);
        return stop.regression();
    }
    private static LiveRecoveryWindow make(boolean bracket,boolean retried,boolean privateProfile,
            boolean known,boolean captured,int attempts,FormingVolumeStop.Regression r){
        return LiveRecoveryWindow.planForMode(bracket,retried,privateProfile,known,captured,M,attempts,
                "synthetic same candle volume decreased",r);
    }
    public static void main(String[] args){
        FormingVolumeStop.Regression minute=regression("1m"),five=regression("5m");
        check(minute!=null&&five!=null,"actual typed regression");
        LiveRecoveryWindow p=make(true,false,false,true,false,9,minute);
        check(p!=null&&p.historicalOnly()&&p.firstAttempts==9&&p.firstRegression==minute,"bracket 1m only");
        check(p.notBefore==M+300000L,"quiet unchanged");
        check(!p.historyWallAllowed(W+302999L)&&p.historyWallAllowed(W+303000L),"wall quiet");
        check(p.take(M+300000L,true,0,0)&&!p.take(M+300001L,true,0,0),"once");
        check(make(true,false,false,true,false,9,five)==null,"no bracket five minute live retry");
        check(make(true,false,false,true,false,9,null)==null,"no bracket without typed receipt");
        check(make(false,false,false,true,false,9,five)!=null,"old non-bracket behavior");
        check(make(true,true,false,true,false,9,minute)==null,"no retry of recovered acquisition");
        check(make(true,false,true,true,false,9,minute)==null,"private profile blocked");
        check(make(true,false,false,false,false,9,minute)==null,"other transport error blocked");
        check(make(true,false,false,true,true,9,minute)==null,"captured recording must not recover");
        check(make(true,false,false,true,false,22,minute)==null,"attempt cap");
        p=make(true,false,false,true,false,9,minute);
        check(!p.take(M+299999L,true,0,0)&&!p.take(M+300000L,true,0,0),"early consumes no request");
        p=make(true,false,false,true,false,9,minute);
        check(!p.take(M+330001L,true,0,0),"expired wake");
        p=make(true,false,false,true,false,9,minute);
        check(!p.take(M+300000L,false,0,0),"foreground required");
        p=make(true,false,false,true,false,9,minute);
        check(!p.take(M+300000L,true,1,0),"rate delay preserved");
        p=make(true,false,false,true,false,9,minute);
        check(!p.take(M+300000L,true,0,1),"quota preserved");
        p=make(true,false,false,true,false,9,minute);p.cancel();
        check(!p.take(M+300000L,true,0,0),"cancel consumes");
        check(LiveRecoveryWindow.shouldPreferTransportFailure("risk · cancelled",false,ClosedPairPolicy.Reason.CANCELLED),"typed cancelled");
        check(!LiveRecoveryWindow.shouldPreferTransportFailure("risk · timeout",false,ClosedPairPolicy.Reason.NETWORK),"specific timeout");
        check(!LiveRecoveryWindow.shouldPreferTransportFailure("risk · quota",false,ClosedPairPolicy.Reason.QUOTA_WAIT),"specific quota");
        System.out.println("BRACKET_VOLUME_RECOVERY_PASS checks="+checks);
    }
}
