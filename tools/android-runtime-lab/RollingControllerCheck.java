package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Future;

public final class RollingControllerCheck {
    static final long WALL=1766649602000L,ELAPSED=100000L;
    static int passed;
    static void check(boolean ok,String label){
        if(!ok)throw new AssertionError(label);
        passed++;System.out.println("PASS "+label);
    }
    static final class Clock implements ClosedPairPolicy.Clock{
        long t;
        Clock(long t){this.t=t;}
        public long wall(){return WALL+t;}
        public long elapsed(){return ELAPSED+t;}
        public void sleep(long ms){t+=ms;}
    }
    static RestClockLedger.Entry entry(String name,long at,long response){
        return new RestClockLedger.Entry(name,WALL+at,WALL+at+response,ELAPSED+at,ELAPSED+at+response);
    }
    static List<RestClockLedger.Entry> initial(){
        List<RestClockLedger.Entry> v=new ArrayList<>();
        for(int i=0;i<19;i++)v.add(entry("initial",5000L+i*3500L,100L));
        return v;
    }
    /** Simulated pacing with actual native budget, not an online response. */
    static long readPair(Clock c,RollingRestBudget b,long step,long offset,List<Long> requests)throws Exception{
        long deadline=c.elapsed()+95000L;
        long end=b.before(deadline,()->true,step,offset,true);
        long start=c.t;requests.add(start);c.t+=500L;
        b.received(entry("period",start,500L),deadline,()->true);
        if(b.before(deadline,()->true,step,offset,false)!=end)throw new AssertionError("pair crossed close");
        start=c.t;requests.add(start);c.t+=500L;
        b.received(entry("period",start,500L),deadline,()->true);
        return end;
    }
    static void coincidentClose(long target,long[] steps,boolean minuteFirst)throws Exception{
        Clock c=new Clock(target-WALL-118000L);
        RollingRestBudget b=new RollingRestBudget(c,WALL,ELAPSED,initial());
        List<Long> requests=new ArrayList<>();
        // Model an established rolling session's recent load, mirroring the
        // observed prior two minute pairs and premiumIndex before 12:00 UTC.
        readPair(c,b,60000L,0L,requests);
        c.t=target-WALL-58000L;
        readPair(c,b,60000L,0L,requests);
        c.t=target-WALL-28176L;
        long due=c.elapsed()+95000L;
        b.before(due,()->true,0L,0L,false);
        long risk=c.t;requests.add(risk);c.t+=500L;
        b.received(entry("premiumIndex",risk,500L),due,()->true);
        c.t=target-WALL;
        long minuteEnd=-1;
        boolean allCurrent=true;
        for(long step:steps){
            long offset=step==604800000L?345600000L:0L;
            long end=readPair(c,b,step,offset,requests);
            if(step==60000L)minuteEnd=end;
            allCurrent &= end==target;
        }
        for(int i=0;i<requests.size();i++){
            long at=requests.get(i);
            int count=0;
            for(long x:requests)if(x<=at&&at-x<95000L)count++;
            if(count>19||i>0&&at-requests.get(i-1)<3500L)throw new AssertionError("quota/pace");
        }
        if(minuteFirst){
            check(allCurrent&&minuteEnd==target&&c.wall()<target+60000L,
                "minute-first native serial budget completes "+steps.length+" independent pairs within target minute");
        }else{
            check(minuteEnd==target+60000L&&!allCurrent,
                "old largest-first reproduces skipped 1m at coincident close");
        }
    }
    static void budgets()throws Exception{
        Clock c=new Clock(73000);
        RollingRestBudget b=new RollingRestBudget(c,WALL,ELAPSED,initial());
        long end=b.before(c.elapsed()+95000L,()->true,60000L,0L,true);
        check(c.t>=103500L,"initial 19 reads count against rolling 95s quota");
        check(c.wall()-end>=2000L&&end+60000L-c.wall()>24000L,"pair starts away from close boundary");
        long first=c.t;c.t+=100;
        b.received(entry("1m",first,100),ELAPSED+168000L,()->true);
        long end2=b.before(ELAPSED+168000L,()->true,60000L,0L,false);
        check(c.t-first>=3500L&&end==end2,"second request respects original gap and same close");
        long second=c.t;c.t+=100;
        b.received(entry("1m",second,100),ELAPSED+168000L,()->true);
        // A series of refreshes never exceeds 19 in an actual 95-second window.
        List<Long> requests=new ArrayList<>();
        for(int i=0;i<19;i++)requests.add(5000L+i*3500L);
        requests.add(first);requests.add(second);
        for(int i=0;i<80;i++){
            long deadline=c.elapsed()+95000;
            b.before(deadline,()->true,0,0,false);
            long at=c.t;requests.add(at);c.t+=100;
            b.received(entry("risk",at,100),deadline,()->true);
        }
        for(int i=0;i<requests.size();i++){
            long at=requests.get(i);int count=0;
            for(long x:requests)if(x<=at&&at-x<95000)count++;
            if(count>19)throw new AssertionError("quota exceeded at "+at);
            if(i>0&&at-requests.get(i-1)<3500)throw new AssertionError("pace");
        }
        check(true,"80 rolling requests preserve global sliding cap and original spacing");
        long four=RollingRestBudget.boundary(WALL,14400000L,0L)+14400000L;
        coincidentClose(four,new long[]{14400000L,3600000L,1800000L,900000L,300000L,60000L},false);
        coincidentClose(four,new long[]{60000L,14400000L,3600000L,1800000L,900000L,300000L},true);
        long week=RollingRestBudget.boundary(WALL,604800000L,345600000L)+604800000L;
        coincidentClose(week,new long[]{60000L,604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L},true);
        Clock d=new Clock(73000);
        b=new RollingRestBudget(d,WALL,ELAPSED,initial());
        try{b.before(d.elapsed()+20000,()->true,0,0,false);throw new AssertionError();}
        catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.DEADLINE,"quota wait cannot extend deadline");}
        try{b.before(d.elapsed()+95000,()->false,0,0,false);throw new AssertionError();}
        catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.CANCELLED,"visibility cancellation sends no request");}
        // Exact measured settlement floor: 21.999 seconds is not eligible;
        // retain the original 95s budget, reserve, pace and cancellation.
        for(long step:new long[]{300000L,900000L,1800000L,3600000L})
        for(long phase:new long[]{0L,9000L,12500L,21999L,22000L,36000L}){
            Clock settle=new Clock(RollingRestBudget.boundary(WALL,step,0L)+step-WALL+phase);
            RollingRestBudget paced=new RollingRestBudget(settle,WALL,ELAPSED,initial());
            long target=settle.wall()-phase,deadline=settle.elapsed()+95000L;
            long chosen=paced.before(deadline,()->true,step,0L,true);
            check(chosen==target&&settle.wall()==target+Math.max(phase,22000L),"measured "+step+" exact settlement floor at phase "+phase);
            long req=settle.t;settle.t+=100L;
            paced.received(entry("5m",req,100),deadline,()->true);
            long other=paced.before(deadline,()->true,step,0L,false);
            check(other==target&&settle.t-req>=3500L,"measured "+step+" fresh second page, same close");
        }
        for(long step:new long[]{60000L,14400000L,86400000L,604800000L})
            check(RollingRestBudget.settlementFloor(step,0L)==0L,"unmeasured "+step+" no assumed floor");
        Clock settle=new Clock(298000L+9000L);
        RollingRestBudget paced=new RollingRestBudget(settle,WALL,ELAPSED,initial());
        try{paced.before(settle.elapsed()+35000L,()->true,300000L,0L,true);throw new AssertionError();}
        catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.DEADLINE,"5m settlement cannot extend response reserve or deadline");}
        settle=new Clock(298000L+9000L);
        paced=new RollingRestBudget(settle,WALL,ELAPSED,initial());
        final Clock during=settle;
        try{paced.before(settle.elapsed()+95000L,()->during.t<310000L,300000L,0L,true);throw new AssertionError();}
        catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.CANCELLED&&during.wall()%300000L<22000L,"cancel during 5m settling, no permit");}
        List<RestClockLedger.Entry> bad=initial();
        bad.set(8,entry("initial",10000,100));
        try{new RollingRestBudget(d,WALL,ELAPSED,bad);throw new AssertionError();}
        catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.RESPONSE,"initial raw request order independently rejected");}
        b=new RollingRestBudget(d,WALL,ELAPSED,initial());
        b.before(d.elapsed()+95000,()->true,0,0,false);
        long req=d.t;d.t+=100;
        try{
            b.received(new RestClockLedger.Entry("risk",WALL+req,WALL+req+100,ELAPSED+req+501,ELAPSED+req+100),d.elapsed()+95000,()->true);
            throw new AssertionError();
        }catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.RESPONSE,"invalid response dual-clock fails closed");}
    }
    static final class TestPort implements RollingForegroundController.Port<String>{
        final Clock clock=new Clock(73000);
        final RollingFrameBuffer roll=new RollingFrameBuffer();
        final CompletableFuture<String> read=new CompletableFuture<>();
        final List<String> displays=new ArrayList<>(),actions=new ArrayList<>();
        int tick,refreshes,applied,prepares,finalizes,completedDecisions;
        boolean wrong,failRead,cancelWithPending,wrongCurrent,stopped,prepareDenied;
        RollingForegroundController.Decision result=RollingForegroundController.Decision.CANDIDATE;
        TestPort(){
            LiveFrameBuffer orig=new LiveFrameBuffer();
            long id=orig.begin(WALL,ELAPSED);
            orig.append(id,WALL+1000,ELAPSED+1000,"initial");
            var snapshot=orig.snapshot(id,WALL+70000,ELAPSED+70000);
            if(!roll.activate(snapshot,orig.snapshot(id,WALL+72000,ELAPSED+72000),ELAPSED+95000))throw new AssertionError();
        }
        public boolean active(){return roll.active()&&!stopped;}
        public long wall(){return clock.wall();}
        public long elapsed(){return clock.elapsed();}
        public void sleep(long ms){clock.sleep(ms);if(tick>=(cancelWithPending?2:11))stopped=true;}
        public RollingFrameBuffer.Batch checkpoint(){
            tick++;
            if(!roll.append(1,wall(),elapsed(),"frame:"+tick))throw new AssertionError();
            return roll.checkpoint(1,wall(),elapsed());
        }
        public RollingFrameBuffer.Receipt acknowledge(RollingFrameBuffer.Batch b,long next){return roll.acknowledge(b,next,wall(),elapsed());}
        public boolean current(RollingFrameBuffer.Receipt r){return roll.currentAcknowledgement(r,1,wall(),elapsed());}
        public RollingForegroundController.Step step(RollingFrameBuffer.Batch b,String completed,long deadline){
            if(completed!=null){if(!"pair".equals(completed))throw new AssertionError();applied++;}
            if(tick==3&&!cancelWithPending){
                if(failRead)read.completeExceptionally(new IllegalStateException("simulated HTTP error"));
                else read.complete("pair");
            }
            return new RollingForegroundController.Step(b.next()+(wrong?1:0),applied==1,applied==0?List.of("period:1m"):List.of());
        }
        public boolean prepare(long deadline){if(applied!=1)throw new AssertionError("stale prepare");prepares++;return !prepareDenied;}
        public RollingForegroundController.Decision finalizeDecision(RollingFrameBuffer.Batch batch,RollingFrameBuffer.Receipt receipt,long deadline){
            if(!current(receipt))throw new AssertionError("stale rollback watermark");
            finalizes++;
            if(wrongCurrent&&finalizes==1)roll.append(1,wall(),elapsed(),"racing raw frame");
            return result;
        }
        public Future<String> refresh(String name){if(!"period:1m".equals(name))throw new AssertionError();refreshes++;return read;}
        public void display(String state){displays.add(state);}
        public void trace(RollingFrameBuffer.Batch b,RollingForegroundController.Step step,RollingFrameBuffer.Receipt ack,
                          boolean current,boolean pending,boolean prepared,String action,String state){
            actions.add(action);
        }
        public void completed(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt r,long deadline){completedDecisions++;}
    }
    public static void main(String[] args)throws Exception{
        budgets();
        TestPort watermark=new TestPort();
        RollingFrameBuffer.Batch b=watermark.checkpoint();
        long at=b.wall+10,trade=b.wall-8000,due=b.elapsed+2000;
        check(RollingDecisionGuard.current(b,b.wall+20,b.elapsed+20,at,trade,due),"rolling private decision fresh native clocks");
        check(!RollingDecisionGuard.current(b,b.wall+20,b.elapsed+20,b.wall-1,trade,due),"decision predates exact checkpoint");
        check(!RollingDecisionGuard.current(b,b.wall+20,b.elapsed+20,at,b.wall+11,due),"future market quote");
        check(!RollingDecisionGuard.current(b,b.wall+2001,b.elapsed+2001,at,trade,due),"private transaction cannot extend handoff");
        check(!RollingDecisionGuard.current(b,b.wall+20,b.elapsed+20,at,trade,b.elapsed+19),"private transaction must fit original deadline");
        check(!RollingDecisionGuard.current(b,b.wall+20,b.elapsed+600,at,trade,due),"clock divergence rejects transaction");
        check(!RollingDecisionGuard.current(b,b.wall+20,b.elapsed+20,at,b.wall-10000,due),"stale quote at transaction");
        TestPort p=new TestPort();new RollingForegroundController<>(p).run();
        check(p.refreshes==1&&p.applied==1&&p.tick>=10,"one async double read while checkpoints continue");
        check(p.prepares==1&&p.finalizes==1&&p.completedDecisions==1&&p.displays.contains("candidate"),"one nonpublishing two-stage evaluation per minute");
        p=new TestPort();p.result=RollingForegroundController.Decision.INCOMPLETE;new RollingForegroundController<>(p).run();
        check(p.finalizes>1&&p.completedDecisions==0&&p.displays.contains("incomplete")&&!p.displays.contains("observed")&&!p.displays.contains("candidate"),"incomplete second proof is not an observed decision");
        p=new TestPort();p.result=RollingForegroundController.Decision.WITHHELD;new RollingForegroundController<>(p).run();
        check(p.finalizes==1&&p.displays.contains("observed")&&!p.displays.contains("candidate"),"actual completed denial stays distinct");
        p=new TestPort();p.prepareDenied=true;new RollingForegroundController<>(p).run();
        check(p.prepares>1&&p.finalizes==0&&p.displays.contains("incomplete")&&!p.displays.contains("observed"),"failed first analysis cannot become a completed observation");
        p=new TestPort();p.wrongCurrent=true;new RollingForegroundController<>(p).run();
        check(p.finalizes==2&&p.displays.contains("candidate"),"racing raw frame requires new first/second decision before candidate state");
        check(p.actions.contains("finalize_STALE")&&p.actions.contains("prepare_OK")&&p.actions.contains("finalize_CANDIDATE"),
            "trace separates native race, first prepare and completed finalization");
        p=new TestPort();p.wrong=true;
        try{new RollingForegroundController<>(p).run();throw new AssertionError();}
        catch(IllegalStateException e){check(p.prepares==0&&p.refreshes==0,"wrong worker sequence rejects before refresh or strategy");}
        p=new TestPort();p.failRead=true;
        try{new RollingForegroundController<>(p).run();throw new AssertionError();}
        catch(java.util.concurrent.ExecutionException e){check(p.prepares==0&&p.applied==0,"REST error aborts, no partial result or decision");}
        p=new TestPort();p.cancelWithPending=true;
        try{new RollingForegroundController<>(p).run();}catch(IllegalStateException ignored){}
        check(p.read.isCancelled()&&p.prepares==0,"cancel pending public refresh on foreground loss");
        System.out.println("rolling controller/budget checks: "+passed);
    }
}
