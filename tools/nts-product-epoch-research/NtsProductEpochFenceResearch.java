package expo.modules.btclocalanalysis;
import java.util.function.BooleanSupplier;

/** Prospective additional identity/lifecycle guard only. Never acquires the
 * original global owner, opens a source/socket, grants market readiness,
 * extends a deadline or commits any journal. Integration must supply the
 * actual native objects and original fresh proof/ack predicates. */
final class NtsProductEpochFenceResearch {
    enum Stop { USER, VISIBILITY, RISK_CHANGE, SOURCE_CAP, AUTH_FAULT, WIRE_ENDED, OTHER }
    enum Phase { IDLE, STARTING, BOUND, REVOKING }
    static final class Epoch {
        private final long id; private final Object owner;
        private final int generation,job;private final long revision;
        private Epoch(long id,Object owner,int generation,int job,long revision){
            this.id=id;this.owner=owner;this.generation=generation;this.job=job;this.revision=revision;
        }
    }
    static final class Current {
        private final Epoch epoch;private final long serial;
        private final Object batch,ack,proof;
        private Current(Epoch e,long serial,Object batch,Object ack,Object proof){
            epoch=e;this.serial=serial;this.batch=batch;this.ack=ack;this.proof=proof;
        }
    }
    static final class Teardown {
        private final Epoch epoch; private final Object source,wire,worker;
        private final Stop why;
        private boolean released,planIssued;
        private Teardown(Epoch e,Object s,Object w,Object p,Stop why){
            epoch=e;source=s;wire=w;worker=p;this.why=why;
        }
    }
    private Phase phase=Phase.IDLE; private long sequence,lastSerial;
    private Epoch active;private Object source,wire,worker;
    private Current current;private Teardown teardown;
    synchronized Phase phase(){return phase;}
    synchronized Epoch begin(Object originalOwner,int generation,int job,long riskRevision,boolean originalPermit){
        if(!originalPermit||phase!=Phase.IDLE||originalOwner==null||generation<0||job<=0||riskRevision<0||sequence==Long.MAX_VALUE)return null;
        phase=Phase.STARTING;lastSerial=0;
        active=new Epoch(++sequence,originalOwner,generation,job,riskRevision);return active;
    }
    /** Register partial resources promptly while STARTING so cancellation
     * during source/worker opening cannot hide a resource from teardown. */
    synchronized boolean remember(Epoch lease,Object newSource,Object newWire,Object newWorker){
        if(lease==null||lease!=active||phase!=Phase.STARTING||
                source!=null&&newSource!=null&&source!=newSource||
                wire!=null&&newWire!=null&&wire!=newWire||
                worker!=null&&newWorker!=null&&worker!=newWorker)return false;
        Object s=newSource==null?source:newSource,w=newWire==null?wire:newWire,p=newWorker==null?worker:newWorker;
        if(s!=null&&(s==w||s==p)||w!=null&&w==p)return false;
        source=s;wire=w;worker=p;return true;
    }
    synchronized boolean bind(Epoch lease,Object realSource,Object realWire,Object realWorker){
        if(lease==null||lease!=active||phase!=Phase.STARTING||realSource==null||realWire==null||realWorker==null||
                realSource==realWire||realWire==realWorker||realSource==realWorker)return false;
        if(!remember(lease,realSource,realWire,realWorker))return false;
        phase=Phase.BOUND;return true;
    }
    synchronized boolean owns(Epoch e,Object owner,int gen,int job,long rev,Object s,Object w,Object p){
        return e!=null&&e==active&&e.id==sequence&&phase==Phase.BOUND&&owner==e.owner&&gen==e.generation&&job==e.job&&rev==e.revision&&
                s==source&&w==wire&&p==worker;
    }
    /** A new *actual acknowledged* step always invalidates the old receipt;
     * a withheld step may not authorize current. A stale old callback does
     * not clear a different active generation. Caller independently checks
     * all actual original native/worker/source/K-line/risk gates. */
    synchronized Current record(Epoch e,long serial,Object batch,Object ack,Object proof,boolean originalCurrent){
        if(e==null||e!=active||phase!=Phase.BOUND)return null;
        if(serial<=lastSerial){current=null;return null;}
        lastSerial=serial;current=null;
        if(!originalCurrent||batch==null||ack==null||proof==null)return null;
        current=new Current(e,serial,batch,ack,proof);return current;
    }
    synchronized boolean exact(Current c,Epoch e,Object batch,Object ack,Object proof){
        return c!=null&&c==current&&e==active&&c.epoch==e&&phase==Phase.BOUND&&
                c.serial==lastSerial&&c.batch==batch&&c.ack==ack&&c.proof==proof;
    }
    synchronized boolean isCurrent(Current c){return c!=null&&c==current&&c.epoch==active&&phase==Phase.BOUND&&c.serial==lastSerial;}
    boolean guard(Current c,BooleanSupplier originalFresh){
        // Do not hold a monitor while original native checks read state.
        // Native source/current ACK/deadline must be re-read on every call.
        try{return originalFresh!=null&&isCurrent(c)&&originalFresh.getAsBoolean()&&isCurrent(c);}
        catch(RuntimeException unavailable){return false;}
    }
    synchronized Teardown revoke(Epoch e,Stop reason){
        if(e==null||e!=active||reason==null||phase==Phase.IDLE||phase==Phase.REVOKING)return null;
        current=null;phase=Phase.REVOKING;teardown=new Teardown(e,source,wire,worker,reason);
        return teardown;
    }
    synchronized boolean release(Teardown t,Object joinedSource,Object joinedWire,Object joinedWorker,
                                 boolean sourceJoined,boolean wireJoined,boolean workerJoined,boolean restJoined,boolean displayCleared){
        // Exact teardown identity and all barriers. A failed join is not an
        // owner release. Caller must still release the original global OWNER.
        if(t==null||t!=teardown||t.epoch!=active||phase!=Phase.REVOKING||
                t.source!=joinedSource||t.wire!=joinedWire||t.worker!=joinedWorker||
                !sourceJoined||!wireJoined||!workerJoined||!restJoined||!displayCleared)return false;
        synchronized(t){t.released=true;}
        active=null;source=wire=worker=null;teardown=null;current=null;lastSerial=0;phase=Phase.IDLE;return true;
    }
    static RollingReconnectPolicy.Plan wirePlan(Teardown t,boolean actualWireEnded,boolean originalOwnerReleased,int used,long now,long rate,long quota){
        // Source cap/auth/time/data/risk/cancel never becomes a wire retry.
        if(t==null||t.why!=Stop.WIRE_ENDED||!actualWireEnded||!originalOwnerReleased)return null;
        synchronized(t){
            if(!t.released||t.planIssued)return null;t.planIssued=true;
            return RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.WIRE_ENDED,used,now,rate,quota);
        }
    }
}
