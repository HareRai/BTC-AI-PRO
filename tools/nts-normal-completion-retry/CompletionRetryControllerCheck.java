package expo.modules.btclocalanalysis;
import java.util.*;
import java.util.concurrent.Future;
/** Synthetic scheduler control only; real controller compiled unchanged
 * except candidate acceptance contract; no market or native proof fabricated. */
final class RollingFrameBuffer {
    static final long HANDOFF_MS=2000L;
    static final class Batch {
        final long wall,elapsed,next;
        Batch(long w,long e,long n){wall=w;elapsed=e;next=n;}
        long next(){return next;}
    }
    static final class Receipt { final boolean accepted=true; }
}
public final class CompletionRetryControllerCheck {
    static void need(boolean x,String m){if(!x)throw new AssertionError(m);}
    static class Port implements RollingForegroundController.Port<Object>{
        long initial,now,ticks,prepares,attempts; final List<Long> accepted=new ArrayList<>();final List<String> actions=new ArrayList<>();final boolean failFirst;
        Port(long start,boolean failFirst){initial=start;this.failFirst=failFirst;}
        public boolean active(){return ticks<10;}
        public long wall(){return initial+now;}
        public long elapsed(){return now;}
        public void sleep(long ms){now+=ms;ticks++;}
        public RollingFrameBuffer.Batch checkpoint(){return new RollingFrameBuffer.Batch(wall(),now,ticks+1);}
        public RollingFrameBuffer.Receipt acknowledge(RollingFrameBuffer.Batch b,long n){return new RollingFrameBuffer.Receipt();}
        public boolean current(RollingFrameBuffer.Receipt r){return true;}
        public RollingForegroundController.Step step(RollingFrameBuffer.Batch b,Object u,long d){return new RollingForegroundController.Step(b.next(),true,Collections.emptyList());}
        public boolean prepare(long d){prepares++;return true;}
        public RollingForegroundController.Decision finalizeDecision(RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long d){return RollingForegroundController.Decision.WITHHELD;}
        public Future<Object> refresh(String n){throw new AssertionError("no refresh");}
        public void display(String s){}
        public void trace(RollingFrameBuffer.Batch b,RollingForegroundController.Step s,RollingFrameBuffer.Receipt a,boolean current,boolean pending,boolean prepared,String action,String state){
            actions.add(action);
            if(action.equals("finalize_COMPLETION_STALE"))need(!current&&!prepared&&!pending&&state.equals("checking"),"stale not presented as current");
        }
        public boolean tryComplete(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long dead){
            need(d==RollingForegroundController.Decision.WITHHELD,"withheld only");attempts++;
            if(failFirst&&attempts==1)return false;
            accepted.add(b.wall/60000);return true;
        }
    }
    static final class OriginalPort implements RollingForegroundController.Port<Object>{
        final Port p=new Port(120000,false);
        public boolean active(){return p.active();}
        public long wall(){return p.wall();}
        public long elapsed(){return p.elapsed();}
        public void sleep(long ms){p.sleep(ms);}
        public RollingFrameBuffer.Batch checkpoint(){return p.checkpoint();}
        public RollingFrameBuffer.Receipt acknowledge(RollingFrameBuffer.Batch b,long n){return p.acknowledge(b,n);}
        public boolean current(RollingFrameBuffer.Receipt r){return p.current(r);}
        public RollingForegroundController.Step step(RollingFrameBuffer.Batch b,Object u,long d){return p.step(b,u,d);}
        public boolean prepare(long d){return p.prepare(d);}
        public RollingForegroundController.Decision finalizeDecision(RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long d){return p.finalizeDecision(b,a,d);}
        public Future<Object> refresh(String n){return p.refresh(n);}
        public void display(String s){p.display(s);}
        public void completed(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long deadline){p.accepted.add(b.wall/60000);}
    }
    public static void main(String[] args)throws Exception{
        Port a=new Port(120000,true);new RollingForegroundController<>(a).run();
        need(a.attempts==2&&a.prepares==2&&a.accepted.equals(Arrays.asList(2L)),"stale same minute genuinely retries once");
        need(Collections.frequency(a.actions,"finalize_COMPLETION_STALE")==1&&Collections.frequency(a.actions,"finalize_WITHHELD")==1,"one stale and one accepted");
        Port b=new Port(119000,true);new RollingForegroundController<>(b).run();
        need(b.attempts==2&&b.accepted.equals(Arrays.asList(2L)),"old minute never relabeled or backfilled");
        Port c=new Port(120000,false);new RollingForegroundController<>(c).run();
        need(c.attempts==1&&c.prepares==1&&c.accepted.equals(Arrays.asList(2L)),"no duplicate after accepted");
        OriginalPort d=new OriginalPort();new RollingForegroundController<>(d).run();
        need(d.p.accepted.equals(Arrays.asList(2L)),"legacy callback once");
        System.out.println("SYNTHETIC_COMPLETION_RETRY_PASS same minute, rollover, exact once; no market");
    }
}
