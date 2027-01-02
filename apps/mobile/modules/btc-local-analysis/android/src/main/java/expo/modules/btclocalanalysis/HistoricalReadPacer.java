package expo.modules.btclocalanalysis;

import java.util.function.BooleanSupplier;

/** Additional wall-receipt pacing for independent closed-history recovery only.
 * Original sampler monotonic 3500ms floor and global quota remain unchanged.
 * Never retimes a page or gives a ready/admission value.
 */
public final class HistoricalReadPacer {
    private final ClosedPairPolicy.Clock clock;
    private final long startWall,startElapsed,deadline;
    private long previousRequested=-1L,previousReceived=-1L;
    public HistoricalReadPacer(ClosedPairPolicy.Clock clock,long deadline) {
        this.clock=clock;this.deadline=deadline;
        startWall=clock.wall();startElapsed=clock.elapsed();
    }
    private void check(BooleanSupplier active) throws ClosedPairPolicy.Failure {
        if(!active.getAsBoolean())throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.CANCELLED);
        long now=clock.elapsed(),wall=clock.wall();
        if(now>=deadline)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
        if(now<startElapsed||wall<startWall||Math.abs((wall-startWall)-(now-startElapsed))>500L)
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
    }
    public void beforeRead(BooleanSupplier active) throws ClosedPairPolicy.Failure {
        while(true){
            check(active);
            long wall=clock.wall();
            // Request timestamps are measured by the reader itself, which may
            // execute a little after the sampler's monotonic start timestamp.
            // Wait rather than reduce the independent wall-evidence requirement.
            long remaining=previousRequested<0L?0L:Math.max(
                ClosedPairPolicy.REQUEST_GAP_MS-(wall-previousRequested),1L-(wall-previousReceived));
            if(remaining<=0L)return;
            if(remaining>=deadline-clock.elapsed())throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
            try{clock.sleep(Math.min(50L,remaining));}
            catch(InterruptedException e){Thread.currentThread().interrupt();throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.CANCELLED);}
        }
    }
    // Historical only: reserve two bounded responses and never anchor a
    // minute pair near its rollover. Waiting does not consume request quota.
    public static long minuteWindowDelay(long wall){
        long phase=Math.floorMod(wall,60000L);
        if(phase<2000L)return 2000L-phase;
        return 60000L-phase<=24000L?62000L-phase:0L;
    }
    public void beforeMinutePair(BooleanSupplier active)throws ClosedPairPolicy.Failure {
        while(true){
            beforeRead(active);
            check(active);
            long wait=minuteWindowDelay(clock.wall());
            if(deadline-clock.elapsed()<=wait+22000L)
                throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
            if(wait==0L)return;
            try{clock.sleep(Math.min(50L,wait));}
            catch(InterruptedException e){Thread.currentThread().interrupt();throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.CANCELLED);}
        }
    }
    public void afterRead(long requested,long received,BooleanSupplier active) throws ClosedPairPolicy.Failure {
        check(active);
        if(requested<startWall||received<requested||received>clock.wall()||
            (previousRequested>=0L&&(requested-previousRequested<ClosedPairPolicy.REQUEST_GAP_MS||requested<=previousReceived)))
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        previousRequested=requested;previousReceived=received;
    }
}
