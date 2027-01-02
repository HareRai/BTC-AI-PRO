package expo.modules.btclocalanalysis;

import java.util.function.BooleanSupplier;

/** Enforce BOTH original 3500ms gaps at the actual recorded public request
 * coordinate, not at an earlier sampler reservation. Same session only;
 * no synthetic clock adjustment, extra quota, retry, or deadline extension. */
final class RollingRequestPacer {
    private final ClosedPairPolicy.Clock clock;
    private final long originWall,originElapsed;
    private final long independentWidth;
    private Stamp previous;
    private long lastReceivedWall=-1,lastReceivedElapsed=-1;
    static final class Stamp {
        private final long wall,elapsed;
        Stamp(long wall,long elapsed){this.wall=wall;this.elapsed=elapsed;}
        long wall(){return wall;}
        long elapsed(){return elapsed;}
    }
    interface Call {
        Stamp begin() throws ClosedPairPolicy.Failure;
        void received(Stamp stamp,long wall,long elapsed)throws ClosedPairPolicy.Failure;
    }
    RollingRequestPacer(ClosedPairPolicy.Clock clock){this(clock,0L);}
    /** Optional isolated-study delay only. Width comes from the original
     * immutable native envelope before public acquisition; no market data.
     * Two arbitrary contained offsets can differ by at most this width.
     * No original deadline, quota, response check, or raw stamp changes. */
    RollingRequestPacer(ClosedPairPolicy.Clock clock,long independentWidth){
        if(independentWidth<0L||independentWidth>300L)throw new IllegalArgumentException("bounded fixed reference width");
        this.clock=clock;this.independentWidth=independentWidth;originWall=clock.wall();originElapsed=clock.elapsed();
    }
    private static ClosedPairPolicy.Failure failure(ClosedPairPolicy.Reason reason){return new ClosedPairPolicy.Failure(reason);}
    private boolean point(long wall,long elapsed){
        return wall>=originWall&&elapsed>=originElapsed&&Math.abs((wall-originWall)-(elapsed-originElapsed))<=500L;
    }
    private void check(long wall,long elapsed,long deadline,BooleanSupplier active)throws ClosedPairPolicy.Failure{
        if(Thread.currentThread().isInterrupted()||!active.getAsBoolean())throw failure(ClosedPairPolicy.Reason.CANCELLED);
        if(elapsed>=deadline)throw failure(ClosedPairPolicy.Reason.DEADLINE);
        if(!point(wall,elapsed)||wall<lastReceivedWall||elapsed<lastReceivedElapsed)
            throw failure(ClosedPairPolicy.Reason.RESPONSE);
    }
    Call call(long deadline,BooleanSupplier active){
        return new Call(){
            private Stamp issued;
            private boolean finished;
            public Stamp begin()throws ClosedPairPolicy.Failure{
                if(issued!=null)throw failure(ClosedPairPolicy.Reason.RESPONSE);
                while(true){
                    long w=clock.wall(),e=clock.elapsed();
                    check(w,e,deadline,active);
                    long wait=previous==null?0L:Math.max(
                        ClosedPairPolicy.REQUEST_GAP_MS-(w-previous.wall()),
                        ClosedPairPolicy.REQUEST_GAP_MS-(e-previous.elapsed()));
                    wait=Math.max(wait,1L-(w-lastReceivedWall));
                    if(independentWidth>0L&&previous!=null){
                        wait=Math.max(wait,Math.max(
                            ClosedPairPolicy.REQUEST_GAP_MS+independentWidth-(e-previous.elapsed()),
                            ClosedPairPolicy.REQUEST_GAP_MS+independentWidth-(w-previous.wall())));
                        wait=Math.max(wait,Math.max(1L+independentWidth-(e-lastReceivedElapsed),
                            1L+independentWidth-(w-lastReceivedWall)));
                    }
                    if(wait<=0){
                        // These exact, unmodified observations go into the
                        // public response evidence and into the next gate.
                        issued=previous=new Stamp(w,e);
                        return issued;
                    }
                    if(wait>=deadline-e)throw failure(ClosedPairPolicy.Reason.DEADLINE);
                    try{clock.sleep(Math.min(wait,100L));}
                    catch(InterruptedException ex){Thread.currentThread().interrupt();throw failure(ClosedPairPolicy.Reason.CANCELLED);}
                }
            }
            public void received(Stamp stamp,long wall,long elapsed)throws ClosedPairPolicy.Failure{
                if(finished||issued==null||stamp!=issued||stamp!=previous||
                    !point(wall,elapsed)||wall<stamp.wall()||elapsed<stamp.elapsed()||
                    wall-stamp.wall()>12000L||elapsed-stamp.elapsed()>10000L)
                    throw failure(ClosedPairPolicy.Reason.RESPONSE);
                long nowWall=clock.wall(),nowElapsed=clock.elapsed();
                check(nowWall,nowElapsed,deadline,active);
                if(wall>nowWall||elapsed>nowElapsed)throw failure(ClosedPairPolicy.Reason.RESPONSE);
                lastReceivedWall=wall;lastReceivedElapsed=elapsed;finished=true;
            }
        };
    }
}
