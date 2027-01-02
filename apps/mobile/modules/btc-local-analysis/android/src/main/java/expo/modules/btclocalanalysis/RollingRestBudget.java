package expo.modules.btclocalanalysis;

import java.util.ArrayDeque;
import java.util.List;
import java.util.function.BooleanSupplier;

/** Serial REST quota and dual-clock pacing shared across the initial proof and
 * all subsequent refreshes of one foreground session. No network or readiness. */
final class RollingRestBudget {
    private static final long BUDGET=ClosedPairPolicy.LIVE_BUDGET_MS;
    private static final long GAP=ClosedPairPolicy.REQUEST_GAP_MS;
    private static final long RESPONSE_RESERVE=24000L;
    // Actual 5m (three), 15m, 30m and 1h (one each) boundaries: early
    // +9/+12.5s pairs disagreed; both independent later pairs agreed.
    // Only measured periods get the 22s floor; no finality guarantee.
    static final long MEASURED_SETTLE_MS=22000L;
    static long settlementFloor(long step,long offset){
        return offset==0L&&(step==300000L||step==900000L||step==1800000L||step==3600000L)?MEASURED_SETTLE_MS:0L;
    }
    private final ClosedPairPolicy.Clock clock;
    private final long originWall,originElapsed;
    private final ArrayDeque<Long> attempts=new ArrayDeque<>();
    private long lastWall,lastElapsed,lastReceived,lastReceivedElapsed;
    private long permitWall=-1,permitElapsed=-1;

    RollingRestBudget(ClosedPairPolicy.Clock clock,long originWall,long originElapsed,
                      List<RestClockLedger.Entry> initial) throws ClosedPairPolicy.Failure {
        this.clock=clock;this.originWall=originWall;this.originElapsed=originElapsed;
        lastWall=lastReceived=originWall-1;lastElapsed=lastReceivedElapsed=originElapsed-1;
        if(initial==null||initial.size()!=RestClockLedger.COUNT)throw invalid();
        for(RestClockLedger.Entry e:initial){
            if(e==null)throw invalid();
            accept(integer(e.requested),integer(e.requestedElapsed),
                integer(e.received),integer(e.receivedElapsed));
        }
    }
    private static ClosedPairPolicy.Failure invalid(){return new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);}
    private static long integer(Object x)throws ClosedPairPolicy.Failure{
        if(!(x instanceof Long||x instanceof Integer))throw invalid();
        return ((Number)x).longValue();
    }
    private boolean point(long w,long e){
        return w>=originWall&&e>=originElapsed&&Math.abs((w-originWall)-(e-originElapsed))<=500L;
    }
    private void accept(long w,long e,long r,long re)throws ClosedPairPolicy.Failure{
        if(!point(w,e)||!point(r,re)||r<w||re<e||r-w>12000L||re-e>10000L||
            w<=lastReceived||e<lastReceivedElapsed||
            !attempts.isEmpty()&&(w-lastWall<GAP||e-lastElapsed<GAP))throw invalid();
        attempts.addLast(e);lastWall=w;lastElapsed=e;lastReceived=r;lastReceivedElapsed=re;
    }
    private void check(long deadline,BooleanSupplier active)throws ClosedPairPolicy.Failure{
        long w=clock.wall(),e=clock.elapsed();
        if(!active.getAsBoolean())throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.CANCELLED);
        if(e>=deadline)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
        if(!point(w,e)||w<lastReceived||e<lastReceivedElapsed||permitElapsed>=0)throw invalid();
    }
    private long pace(long w,long e,int slots){
        while(!attempts.isEmpty()&&e-attempts.peekFirst()>=BUDGET)attempts.removeFirst();
        long wait=Math.max(0L,Math.max(GAP-(w-lastWall),GAP-(e-lastElapsed)));
        wait=Math.max(wait,1L-(w-lastReceived));
        int release=attempts.size()+slots-RestClockLedger.COUNT;
        if(release>0){
            int seen=0;
            for(long start:attempts)if(++seen==release){
                wait=Math.max(wait,BUDGET-(e-start));break;
            }
        }
        return wait;
    }
    static long boundary(long wall,long step,long offset){
        return Math.floorDiv(wall-offset,step)*step+offset;
    }
    private static long pairWait(long wall,long step,long offset){
        long phase=wall-boundary(wall,step,offset);
        long settle=Math.max(2000L,settlementFloor(step,offset));
        if(phase<settle)return settle-phase;
        return step-phase<=RESPONSE_RESERVE?step-phase+settle:0L;
    }
    /** Reserve one or two slots before starting, accounting for actual initial
     * requests. Reserve two for a pair, to avoid waiting mid-pair for quota. */
    long before(long deadline,BooleanSupplier active,long step,long offset,boolean firstPair)throws InterruptedException,ClosedPairPolicy.Failure{
        while(true){
            check(deadline,active);
            long w=clock.wall(),e=clock.elapsed();
            long wait=pace(w,e,firstPair?2:1);
            if(firstPair){
                if(step<60000L)throw invalid();
                wait=Math.max(wait,pairWait(w,step,offset));
            }
            long reserve=firstPair?RESPONSE_RESERVE:10000L;
            if(wait+reserve>=deadline-e)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
            if(wait<=0L){
                permitWall=w;permitElapsed=e;
                return step>0?boundary(w,step,offset):0L;
            }
            clock.sleep(Math.min(wait,100L));
        }
    }
    void received(RestClockLedger.Entry evidence,long deadline,BooleanSupplier active)throws ClosedPairPolicy.Failure{
        if(permitElapsed<0||evidence==null)throw invalid();
        long w=integer(evidence.requested),e=integer(evidence.requestedElapsed),
            r=integer(evidence.received),re=integer(evidence.receivedElapsed);
        if(w<permitWall||e<permitElapsed||r>clock.wall()||re>clock.elapsed())throw invalid();
        permitElapsed=permitWall=-1L;
        accept(w,e,r,re);check(deadline,active);
    }
}
