package expo.modules.btclocalanalysis;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Incremental continuation of one originally bounded socket capture. This
 * is a transport proof only: an acknowledgement never authorizes a strategy.
 * The native controller must independently confirm the original strict
 * initial replay before activation, and invalidate on transport/worker fault.
 */
public final class RollingFrameBuffer {
    static final long HANDOFF_MS=2000L, CHECKPOINT_MS=25000L;
    private static final long MAX_SAFE_SEQUENCE=9007199254740991L;

    public static final class Batch {
        public final long session,startWall,startElapsed,wall,elapsed,first;
        public final List<LiveFrameBuffer.Frame> frames;
        private Batch(long session,long startWall,long startElapsed,long wall,long elapsed,
                      long first,List<LiveFrameBuffer.Frame> frames){
            this.session=session;this.startWall=startWall;this.startElapsed=startElapsed;
            this.wall=wall;this.elapsed=elapsed;this.first=first;
            this.frames=Collections.unmodifiableList(frames);
        }
        public long next(){return first+frames.size();}
    }

    public static final class Receipt {
        public final boolean accepted,caughtUp;
        private Receipt(boolean accepted,boolean caughtUp){
            this.accepted=accepted;this.caughtUp=caughtUp;
        }
    }

    private boolean used,active;
    private long session,startWall,startElapsed,ackWall,ackElapsed,lastWall,lastElapsed,first;
    private int bytes;
    private Batch inFlight;
    private Receipt latestReceipt;
    private final ArrayList<LiveFrameBuffer.Frame> pending=new ArrayList<>();

    private void stop(){active=false;bytes=0;pending.clear();inFlight=null;latestReceipt=null;}
    public synchronized void invalidate(){stop();}
    public synchronized boolean active(){return active;}

    /** No extension or bypass of the initial 95s acquisition deadline. */
    public synchronized boolean activate(LiveFrameBuffer.Snapshot initial,
                                         LiveFrameBuffer.Snapshot current,long originalDeadline){
        if(used)return false;
        used=true;
        if(initial==null||current==null||initial.session<=0L||
            initial.session!=current.session||initial.startWall!=current.startWall||
            initial.startElapsed!=current.startElapsed||initial.frames.isEmpty()||
            current.frames.size()<initial.frames.size()||
            initial.wall>current.wall||initial.elapsed>current.elapsed||
            current.elapsed>=originalDeadline||
            current.elapsed-initial.startElapsed>=LiveFrameBuffer.DURATION_MS)return false;
        for(int i=0;i<initial.frames.size();i++)
            if(initial.frames.get(i)!=current.frames.get(i))return false;
        session=initial.session;startWall=initial.startWall;startElapsed=initial.startElapsed;
        ackWall=lastWall=initial.wall;ackElapsed=lastElapsed=initial.elapsed;
        first=initial.frames.size();
        if(!point(initial.wall,initial.elapsed)||!point(current.wall,current.elapsed)||
            current.wall-initial.wall>CHECKPOINT_MS||current.elapsed-initial.elapsed>CHECKPOINT_MS)
            return false;
        active=true;
        for(int i=initial.frames.size();i<current.frames.size();i++){
            LiveFrameBuffer.Frame frame=current.frames.get(i);
            if(!appendFrame(frame.wall,frame.elapsed,frame.raw))return false;
        }
        if(current.wall<lastWall||current.elapsed<lastElapsed){stop();return false;}
        lastWall=current.wall;lastElapsed=current.elapsed;
        return true;
    }

    private boolean point(long wall,long elapsed){
        return wall>=startWall&&elapsed>=startElapsed&&
            Math.abs((wall-startWall)-(elapsed-startElapsed))<=500L;
    }
    private boolean bounded(long wall,long elapsed){
        return active&&point(wall,elapsed)&&wall>=lastWall&&elapsed>=lastElapsed&&
            wall-ackWall<=CHECKPOINT_MS&&elapsed-ackElapsed<=CHECKPOINT_MS&&
            (inFlight==null||wall-inFlight.wall<=HANDOFF_MS&&
                elapsed-inFlight.elapsed<=HANDOFF_MS);
    }
    private boolean appendFrame(long wall,long elapsed,String raw){
        if(!bounded(wall,elapsed)||raw==null||raw.length()>LiveFrameBuffer.MAX_FRAME_BYTES||
            pending.size()>=LiveFrameBuffer.MAX_FRAMES||
            first+pending.size()>=MAX_SAFE_SEQUENCE){stop();return false;}
        int n=raw.getBytes(StandardCharsets.UTF_8).length;
        if(n>LiveFrameBuffer.MAX_FRAME_BYTES||n>LiveFrameBuffer.MAX_BYTES-bytes){
            stop();return false;
        }
        pending.add(new LiveFrameBuffer.Frame(wall,elapsed,raw));bytes+=n;
        lastWall=wall;lastElapsed=elapsed;
        return true;
    }
    public synchronized boolean append(long expected,long wall,long elapsed,String raw){
        if(!active||expected!=session){stop();return false;}
        return appendFrame(wall,elapsed,raw);
    }
    public synchronized boolean checkAlive(long expected,long wall,long elapsed){
        if(!active||expected!=session||!bounded(wall,elapsed)){stop();return false;}
        lastWall=wall;lastElapsed=elapsed;
        return true;
    }
    public synchronized Batch checkpoint(long expected,long wall,long elapsed){
        if(!active||expected!=session||!bounded(wall,elapsed)){stop();return null;}
        if(inFlight!=null)return null; // no second outstanding worker batch
        if(elapsed<=ackElapsed)return null;
        lastWall=wall;lastElapsed=elapsed;
        inFlight=new Batch(session,startWall,startElapsed,wall,elapsed,first,new ArrayList<>(pending));
        return inFlight;
    }
    /**
     * Acknowledge only the exact immutable batch. Later received frames remain
     * queued. A caught-up receipt is merely a transport fact, NOT admission
     * or publication permission.
     */
    public synchronized Receipt acknowledge(Batch issued,long next,long wall,long elapsed){
        if(!active||issued==null||issued!=inFlight||next!=issued.next()||
            !bounded(wall,elapsed)||wall<issued.wall||elapsed<issued.elapsed||
            wall-issued.wall>HANDOFF_MS||elapsed-issued.elapsed>HANDOFF_MS){
            stop();return new Receipt(false,false);
        }
        int n=issued.frames.size();
        for(int i=0;i<n;i++){
            if(pending.get(i)!=issued.frames.get(i)){stop();return new Receipt(false,false);}
            bytes-=pending.get(i).raw.getBytes(StandardCharsets.UTF_8).length;
        }
        pending.subList(0,n).clear();
        first=next;ackWall=issued.wall;ackElapsed=issued.elapsed;
        lastWall=wall;lastElapsed=elapsed;inFlight=null;
        latestReceipt=new Receipt(true,pending.isEmpty());
        return latestReceipt;
    }

    /**
     * A one-session current transport-watermark check. A receipt valid when
     * issued is no longer current if a later raw frame or batch arrived.
     * This does NOT replace independent market/strategy/risk validation.
     */
    public synchronized boolean currentAcknowledgement(Receipt receipt,long expected,long wall,long elapsed){
        if(!active||expected!=session)return false;
        if(!bounded(wall,elapsed)){stop();return false;}
        lastWall=wall;lastElapsed=elapsed;
        return receipt!=null&&receipt==latestReceipt&&receipt.accepted&&receipt.caughtUp&&
            inFlight==null&&pending.isEmpty()&&
            wall-ackWall<=HANDOFF_MS&&elapsed-ackElapsed<=HANDOFF_MS&&
            Math.floorDiv(wall,60000L)==Math.floorDiv(ackWall,60000L);
    }
}
