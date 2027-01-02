package expo.modules.btclocalanalysis;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Bounded session evidence, not a market-data parser or strategy signal. */
public final class LiveFrameBuffer {
    static final long DURATION_MS=95000;
    static final int MAX_FRAMES=4096,MAX_BYTES=8*1024*1024,MAX_FRAME_BYTES=1048576;
    public static final class Frame {
        public final long wall,elapsed;
        public final String raw;
        Frame(long wall,long elapsed,String raw){this.wall=wall;this.elapsed=elapsed;this.raw=raw;}
    }
    public static final class Snapshot {
        public final long session,startWall,startElapsed,wall,elapsed;
        public final List<Frame> frames;
        Snapshot(long session,long startWall,long startElapsed,long wall,long elapsed,List<Frame> frames) {
            this.session=session;this.startWall=startWall;this.startElapsed=startElapsed;
            this.wall=wall;this.elapsed=elapsed;this.frames=Collections.unmodifiableList(frames);
        }
    }
    // Scheduling hint only. The replay still checks all original raw data
    // and the original strict ten-second, non-future strategy freshness rule.
    public static boolean freshTradeHint(long wall,long tradeTime){
        return tradeTime>0&&tradeTime<=wall&&wall-tradeTime<=10000L;
    }
    public static long freshWaitSlice(long wall,long elapsed,long deadline,long minuteEnd){
        if(minuteEnd<=0||wall<minuteEnd||wall-minuteEnd>=59900L||elapsed>=deadline)return 0L;
        return Math.min(100L,Math.min(deadline-elapsed,59900L-(wall-minuteEnd)));
    }
    // The dual initial path may use one additional 3s opportunity INSIDE
    // the existing 95s acquisition deadline, reserving the existing 15s
    // Worker handoff window. A future hint is never a fresh quote.
    public static long dualFutureWaitUntil(long wall,long elapsed,long deadline,long minuteEnd,long tradeTime){
        if(tradeTime<=wall||tradeTime-wall>5000L)return elapsed;
        long until=Math.min(deadline-15000L,elapsed+3000L);
        return freshWaitSlice(wall,elapsed,until,minuteEnd)>0?until:elapsed;
    }
    public static long quoteWaitSlice(long wall,long elapsed,long deadline,long minuteEnd,long tradeTime){
        long slice=freshWaitSlice(wall,elapsed,deadline,minuteEnd);
        if(slice<=0)return 0L;
        // Check the actual clock at the hint timestamp; never round forward.
        return tradeTime>wall?Math.min(slice,tradeTime-wall):slice;
    }
    private long session,startWall,startElapsed,lastElapsed;
    private int bytes;
    private boolean active;
    // First failure only; keep bounded counters, never retain invalid raw payload.
    private String rejection="";
    private int rejectedFrames,rejectedBytes;
    synchronized String rejectionReceipt(){
        return rejection.isEmpty()?"none":rejection+":frames="+rejectedFrames+":bytes="+rejectedBytes;
    }
    private void reject(String reason){
        if(rejection.isEmpty()){rejection=reason;rejectedFrames=frames.size();rejectedBytes=bytes;}
        clear();
    }
    private final ArrayList<Frame> frames=new ArrayList<>();
    public synchronized long begin(long wall,long elapsed) {
        clear();rejection="";rejectedFrames=rejectedBytes=0;
        active=true;session++;startWall=wall;startElapsed=lastElapsed=elapsed;
        return session;
    }
    private void clear(){active=false;bytes=0;frames.clear();}
    public synchronized void invalidate(long id) {if(id==session)clear();}
    private String clockRejection(long wall,long elapsed){
        if(elapsed<lastElapsed)return "ELAPSED_ORDER";
        if(elapsed-startElapsed>=DURATION_MS)return "DURATION";
        if(wall<startWall)return "WALL_ORDER";
        // Same original 500ms bound; diagnostic only, no clock correction.
        return Math.abs((wall-startWall)-(elapsed-startElapsed))<=500?null:"CLOCK_DIVERGENCE";
    }
    public synchronized boolean append(long id,long wall,long elapsed,String raw) {
        if(id!=session || !active)return false;
        // Original rejection order, limits and clearing semantics are retained.
        if(raw==null){reject("MISSING_RAW");return false;}
        if(raw.length()>MAX_FRAME_BYTES){reject("FRAME_LENGTH");return false;}
        String clock=clockRejection(wall,elapsed);
        if(clock!=null){reject(clock);return false;}
        int size=raw.getBytes(StandardCharsets.UTF_8).length;
        if(size>MAX_FRAME_BYTES){reject("FRAME_BYTES");return false;}
        if(frames.size()>=MAX_FRAMES){reject("FRAME_COUNT");return false;}
        if(size>MAX_BYTES-bytes){reject("BYTE_COUNT");return false;}
        lastElapsed=elapsed;bytes+=size;frames.add(new Frame(wall,elapsed,raw));
        return true;
    }
    // Called under the observation socket's record lock; the hint and all
    // buffered frames belong to the same capture, with one actual wall time.
    // A failed hint does not change the evidence or relax replay validation.
    public synchronized Snapshot snapshotIfFresh(long id,long wall,long elapsed,long tradeTime) {
        if(!freshTradeHint(wall,tradeTime))return null;
        return snapshot(id,wall,elapsed);
    }
    public synchronized Snapshot snapshot(long id,long wall,long elapsed) {
        if(id!=session || !active)return null;
        String clock=clockRejection(wall,elapsed);
        if(clock!=null){reject(clock);return null;}
        return new Snapshot(session,startWall,startElapsed,wall,elapsed,new ArrayList<>(frames));
    }
}
