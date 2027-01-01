package expo.modules.btclocalanalysis;

import java.util.List;
import java.util.function.BooleanSupplier;
import org.json.JSONArray;
import org.json.JSONObject;

/** One bounded, serial public refresh. It never retries a failed/partial pair. */
final class RollingPublicReader {
    private final RollingRestBudget budget;
    private final ClosedPairPolicy.Clock clock;
    private final BooleanSupplier active;
    private final RollingRequestPacer requestPacer;
    // Optional additional reject-only bounds for isolated research. The
    // ordinary reader retains exactly the original path when absent.
    interface ReferenceGuard {
        long[] bounds(long wall,long elapsed);
    }
    private final ReferenceGuard reference;
    private static final String[] PERIODS={"1m","5m","15m","30m","1h","4h","1d","1w"};
    private static final long[] STEPS={60000L,300000L,900000L,1800000L,3600000L,14400000L,86400000L,604800000L};
    RollingPublicReader(ClosedPairPolicy.Clock clock,long originWall,long originElapsed,
                        List<RestClockLedger.Entry> initial,BooleanSupplier active,RollingRequestPacer requestPacer)throws ClosedPairPolicy.Failure{
        this(clock,originWall,originElapsed,initial,active,requestPacer,null);
    }
    RollingPublicReader(ClosedPairPolicy.Clock clock,long originWall,long originElapsed,
                        List<RestClockLedger.Entry> initial,BooleanSupplier active,RollingRequestPacer requestPacer,
                        ReferenceGuard reference)throws ClosedPairPolicy.Failure{
        this.clock=clock;this.active=active;this.requestPacer=java.util.Objects.requireNonNull(requestPacer);
        this.reference=reference;budget=new RollingRestBudget(clock,originWall,originElapsed,initial);
    }
    private long settleRemaining(long wall,long elapsed,long step,long offset,long end,long settle)
        throws ClosedPairPolicy.Failure{
        long[] b=reference.bounds(wall,elapsed);
        if(b==null||b.length!=2||b[0]>b[1])throw boundary();
        if(step==0L)return 0L;
        if(RollingRestBudget.boundary(wall,step,offset)!=end||
           RollingRestBudget.boundary(b[0],step,offset)!=end||
           RollingRestBudget.boundary(b[1],step,offset)!=end)throw boundary();
        return NtsFourHourSettlement.waitRemaining(wall,b[0],end,settle);
    }
    private RollingRequestPacer.Call guarded(long deadline,long step,long offset,long end,long settle)
        throws InterruptedException,ClosedPairPolicy.Failure{
        if(reference==null)return requestPacer.call(deadline,active);
        // Wait only before actual request issuance for a certified earliest
        // settlement coordinate, never extend the original reader deadline.
        while(true){
            requireActive();
            long w=clock.wall(),e=clock.elapsed();
            if(e>=deadline)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
            long wait=settleRemaining(w,e,step,offset,end,settle);
            if(wait<=0L)break;
            if(wait>=deadline-e)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.DEADLINE);
            clock.sleep(Math.min(wait,100L));
        }
        final RollingRequestPacer.Call raw=requestPacer.call(deadline,active);
        return new RollingRequestPacer.Call(){
            public RollingRequestPacer.Stamp begin()throws ClosedPairPolicy.Failure{
                RollingRequestPacer.Stamp s=raw.begin();
                if(settleRemaining(s.wall(),s.elapsed(),step,offset,end,settle)>0L)throw boundary();
                return s;
            }
            public void received(RollingRequestPacer.Stamp s,long wall,long elapsed)throws ClosedPairPolicy.Failure{
                raw.received(s,wall,elapsed);
                if(settleRemaining(wall,elapsed,step,offset,end,0L)>0L)throw boundary();
            }
        };
    }
    private static RestClockLedger.Entry evidence(String name,JSONObject row){
        return new RestClockLedger.Entry(name,row.opt("requested"),row.opt("received"),
            row.opt("requestedElapsed"),row.opt("receivedElapsed"),row.opt("end"));
    }
    private static ClosedPairPolicy.Failure boundary(){return new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.BOUNDARY);}
    private void requireActive()throws ClosedPairPolicy.Failure{
        if(!active.getAsBoolean()||Thread.currentThread().isInterrupted())
            throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.CANCELLED);
    }
    JSONObject refresh(String key)throws Exception{
        long deadline=clock.elapsed()+ClosedPairPolicy.LIVE_BUDGET_MS;
        if(key==null)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        if(key.startsWith("risk:")){
            String name=key.substring(5);
            if(!java.util.Arrays.asList(PublicRiskReader.INPUTS).contains(name))throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
            budget.before(deadline,active,0L,0L,false);
            requireActive();
            JSONObject value=PublicRiskReader.read(name,0L,guarded(deadline,0L,0L,0L,0L));
            budget.received(evidence(name,value),deadline,active);
            return new JSONObject().put("kind","risk").put("name",name).put("value",value);
        }
        if(!key.startsWith("period:"))throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        String name=key.substring(7);
        int i=java.util.Arrays.asList(PERIODS).indexOf(name);
        if(i<0)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        long step=STEPS[i],offset="1w".equals(name)?345600000L:0L;
        long end=budget.before(deadline,active,step,offset,true);
        long floor=NtsFourHourSettlement.floor(reference!=null,step,offset,RollingRestBudget.settlementFloor(step,offset));
        JSONArray pair=new JSONArray();
        for(int page=0;page<2;page++){
            if(page==1&&budget.before(deadline,active,step,offset,false)!=end)throw boundary();
            if(RollingRestBudget.boundary(clock.wall(),step,offset)!=end)throw boundary();
            requireActive();
            JSONObject row=ClosedBarReader.readCandles(name,end,guarded(deadline,step,offset,end,page==0?floor:0L));
            budget.received(evidence(name,row),deadline,active);
            if((page==0&&(row.getLong("requested")-end<RollingRestBudget.settlementFloor(step,offset)||
                         row.getLong("requested")-end<floor))||
                row.getLong("end")!=end||RollingRestBudget.boundary(row.getLong("requested"),step,offset)!=end||
                RollingRestBudget.boundary(row.getLong("received"),step,offset)!=end||
                RollingRestBudget.boundary(clock.wall(),step,offset)!=end)throw boundary();
            pair.put(row);
        }
        return new JSONObject().put("kind","period").put("name",name).put("pair",pair);
    }
}
