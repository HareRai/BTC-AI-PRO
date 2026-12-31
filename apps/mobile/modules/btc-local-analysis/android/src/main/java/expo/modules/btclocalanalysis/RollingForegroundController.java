package expo.modules.btclocalanalysis;

import java.util.List;
import java.util.concurrent.Future;

/** Single foreground owner for the real rolling transport. The public
 * REST reader is serialized on its own executor so it cannot stall WS
 * checkpoints. Positive finalization may trigger only a private rollback; no publication. */
final class RollingForegroundController<T> {
    static final long TICK_MS=500L;
    enum Decision { INCOMPLETE, WITHHELD, CANDIDATE }
    interface Port<T>{
        boolean active();
        long wall();
        long elapsed();
        void sleep(long ms)throws InterruptedException;
        RollingFrameBuffer.Batch checkpoint();
        RollingFrameBuffer.Receipt acknowledge(RollingFrameBuffer.Batch batch,long next);
        boolean current(RollingFrameBuffer.Receipt receipt);
        Step step(RollingFrameBuffer.Batch batch,T completed,long deadline)throws Exception;
        boolean prepare(long deadline)throws Exception;
        Decision finalizeDecision(RollingFrameBuffer.Batch batch,RollingFrameBuffer.Receipt receipt,long deadline)throws Exception;
        Future<T> refresh(String name);
        void display(String state);
        // Fixed codes/counters only, no payload or private risk parameters.
        default void trace(RollingFrameBuffer.Batch batch,Step step,RollingFrameBuffer.Receipt ack,
                           boolean current,boolean pending,boolean prepared,String action,String state){}
        default void completed(Decision decision,RollingFrameBuffer.Batch batch,
                               RollingFrameBuffer.Receipt receipt,long deadline){}
    }
    static final class Step{
        final long next;
        final boolean ready;
        final List<String> needs;
        Step(long next,boolean ready,List<String> needs){
            this.next=next;this.ready=ready;this.needs=java.util.Collections.unmodifiableList(new java.util.ArrayList<>(needs));
        }
    }
    private final Port<T> port;
    RollingForegroundController(Port<T> port){this.port=port;}
    void run()throws Exception{
        Future<T> pending=null;
        boolean prepared=false;
        long beforeFrame=-1,preparedUntil=-1,evaluatedMinute=Long.MIN_VALUE;
        String shown="";
        try{
            while(port.active()){
                T completed=null;
                if(pending!=null&&pending.isDone()){
                    completed=pending.get(); // failure aborts the exact session; no reused first page
                    if(completed==null)throw new IllegalStateException("empty public refresh");
                    pending=null;
                }
                RollingFrameBuffer.Batch batch=port.checkpoint();
                if(batch==null){port.sleep(30L);continue;}
                long until=batch.elapsed+RollingFrameBuffer.HANDOFF_MS;
                Step step=port.step(batch,completed,until);
                if(step==null||step.next!=batch.next()||port.elapsed()>until||!port.active())
                    throw new IllegalStateException("rolling worker receipt");
                RollingFrameBuffer.Receipt ack=port.acknowledge(batch,step.next);
                if(ack==null||!ack.accepted)throw new IllegalStateException("rolling acknowledgement");
                boolean current=step.ready&&port.current(ack);
                if(!step.ready||completed!=null||!step.needs.isEmpty())prepared=false;
                if(pending==null&&!step.needs.isEmpty()){
                    pending=port.refresh(step.needs.get(0));
                    if(pending==null)throw new IllegalStateException("public refresh unavailable");
                }
                String state=current?"admitted":"checking",action="none";
                // One strategy evaluation per confirmed minute. A pending or
                // required refresh never permits evaluating older evidence.
                if(current&&pending==null&&step.needs.isEmpty()){
                    long minute=Math.floorDiv(batch.wall,60000L);
                    if(prepared&&port.elapsed()>preparedUntil)prepared=false;
                    if(prepared&&step.next>beforeFrame){
                        long decisionDeadline=Math.min(until,preparedUntil);
                        Decision decision=port.finalizeDecision(batch,ack,decisionDeadline);
                        if(decision==null)throw new IllegalStateException("rolling decision receipt");
                        prepared=false;
                        action="finalize_"+decision.name();
                        // A native raw frame racing the final computation
                        // revokes the result even if the independent check passed.
                        if(port.elapsed()<=decisionDeadline&&port.current(ack)){
                            if(decision!=Decision.INCOMPLETE){
                                evaluatedMinute=minute;
                                port.completed(decision,batch,ack,decisionDeadline);
                            }
                            state=switch(decision){
                                case INCOMPLETE->"incomplete";
                                case WITHHELD->"observed";
                                case CANDIDATE->"candidate";
                            };
                        }else {state="checking";action="finalize_STALE";}
                    }else if(!prepared&&minute!=evaluatedMinute){
                        long start=port.elapsed();
                        if(port.prepare(until)){
                            prepared=true;beforeFrame=step.next;preparedUntil=start+8000L;action="prepare_OK";
                        }else if(port.current(ack)){
                            action="prepare_INCOMPLETE";
                            state="incomplete";
                        }else {state="checking";action="prepare_STALE";}
                    }
                }else if(!current||pending!=null)state="checking";
                if(!port.active())break;
                port.trace(batch,step,ack,current,pending!=null,prepared,action,state);
                if(!shown.equals(state)){port.display(state);shown=state;}
                port.sleep(TICK_MS);
            }
        }finally{
            if(pending!=null)pending.cancel(true);
        }
    }
}
