package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.function.BooleanSupplier;

/** Bounded, serial sampling of two independent pages. Pure policy for deterministic tests. */
public final class ClosedPairPolicy {
    public enum Reason {
        NETWORK("网络异常或超时"), RATE_LIMIT("行情接口限流，已暂停读取"),
        HTTP("行情HTTP响应异常"), RESPONSE("行情响应异常"),
        BOUNDARY("收盘边界已变化"), DEADLINE("读取时间上限"),
        CANCELLED("读取已取消");
        public final String label;
        Reason(String label) { this.label=label; }
    }
    public static final class Failure extends Exception {
        public final Reason reason;
        public Failure(Reason reason) { super(reason.label); this.reason=reason; }
    }
    public interface Clock {
        long wall();
        long elapsed();
        void sleep(long duration) throws InterruptedException;
    }
    public interface Reader<T> {
        T read(String period,long end) throws Failure;
    }
    public static final class Result<T> {
        public final List<T> pages;
        public final Reason reason;
        public final int requests;
        Result(List<T> pages,Reason reason,int requests) {
            this.pages=Collections.unmodifiableList(new ArrayList<>(pages));
            this.reason=reason;this.requests=requests;
        }
    }

    private final Clock clock;
    private final long deadline;
    private long lastStarted;
    private boolean started;
    public ClosedPairPolicy(Clock clock,long deadline){this.clock=clock;this.deadline=deadline;}
    private static long boundary(long wall,long step,long offset){return Math.floorDiv(wall-offset,step)*step+offset;}
    private Reason availability(BooleanSupplier active) {
        if(!active.getAsBoolean())return Reason.CANCELLED;
        return clock.elapsed()>=deadline?Reason.DEADLINE:null;
    }

    // Every higher timeframe boundary is also a UTC five-minute boundary.
    // Wait before opening a socket, rather than using now-obsolete pages or
    // raising request frequency. The minute itself is still checked at capture.
    public static final long LIVE_BUDGET_MS=95000L;
    private static final long WINDOW_MS=300000L, SETTLE_MS=2000L;
    public static long liveWindowDelay(long wall) {
        long phase=Math.floorMod(wall,WINDOW_MS);
        if(phase<SETTLE_MS)return SETTLE_MS-phase;
        long remaining=WINDOW_MS-phase;
        return remaining<=LIVE_BUDGET_MS?remaining+SETTLE_MS:0L;
    }
    public static boolean awaitLiveWindow(Clock clock,BooleanSupplier active)throws InterruptedException {
        long wall=clock.wall(),elapsed=clock.elapsed();
        long delay=liveWindowDelay(wall);
        while(active.getAsBoolean()){
            long spent=clock.elapsed()-elapsed;
            if(spent<0||Math.abs(clock.wall()-wall-spent)>500L||spent>delay+500L)return false;
            long remaining=liveWindowDelay(clock.wall());
            if(remaining==0)return true;
            clock.sleep(Math.min(remaining,250L));
        }
        return false;
    }

    /** For same-session public metadata; same global pacing/deadline, never retries. */
    public <T> Result<T> readOne(String name,Reader<T> reader,BooleanSupplier active)throws InterruptedException {
        Reason reason=availability(active);
        if(reason==null&&started)clock.sleep(Math.max(0,2500L-(clock.elapsed()-lastStarted)));
        if(reason==null)reason=availability(active);
        if(reason!=null)return new Result<>(Collections.emptyList(),reason,0);
        lastStarted=clock.elapsed();started=true;
        try {
            T row=reader.read(name,0);
            reason=availability(active);
            if(reason==null&&row==null)reason=Reason.RESPONSE;
            return reason==null?new Result<>(Collections.singletonList(row),null,1):
                new Result<>(Collections.emptyList(),reason,1);
        } catch(Failure e){return new Result<>(Collections.emptyList(),e.reason,1);}
    }

    public <T> Result<T> read(String period,long step,long offset,Reader<T> reader,BooleanSupplier active) throws InterruptedException {
        int requests=0;
        // Only the minute interval gets one replacement pair. Other intervals
        // retain the existing two-read behavior; no retry on 429 or invalid data.
        final int maxPairs="1m".equals(period)?2:1;
        for(int attempt=0;attempt<maxPairs;attempt++){
            Reason reason=availability(active);
            if(reason!=null)return new Result<>(Collections.emptyList(),reason,requests);
            long end=boundary(clock.wall(),step,offset);
            List<T> pair=new ArrayList<>(2);
            for(int page=0;page<2;page++){
                reason=availability(active);
                if(reason!=null)break;
                if(started)clock.sleep(Math.max(0,2500L-(clock.elapsed()-lastStarted)));
                reason=availability(active);
                if(reason!=null)break;
                if(boundary(clock.wall(),step,offset)!=end){reason=Reason.BOUNDARY;break;}
                lastStarted=clock.elapsed();started=true;requests++;
                try {
                    T response=reader.read(period,end);
                    reason=availability(active);
                    if(reason!=null)break;
                    if(boundary(clock.wall(),step,offset)!=end){reason=Reason.BOUNDARY;break;}
                    if(response==null){reason=Reason.RESPONSE;break;}
                    pair.add(response);
                }catch(Failure failure){reason=failure.reason;break;}
            }
            if(reason==null&&pair.size()==2)return new Result<>(pair,null,requests);
            if(reason==null)reason=Reason.RESPONSE;
            // Throw away *both* old pages rather than mix timestamps or reuse
            // a first page from the failed pair.
            if(attempt+1>=maxPairs||(reason!=Reason.NETWORK&&reason!=Reason.BOUNDARY))
                return new Result<>(Collections.emptyList(),reason,requests);
        }
        throw new AssertionError("unreachable");
    }
}
