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
    private static final String[] PERIODS={"1m","5m","15m","30m","1h","4h","1d","1w"};
    private static final long[] STEPS={60000L,300000L,900000L,1800000L,3600000L,14400000L,86400000L,604800000L};
    RollingPublicReader(ClosedPairPolicy.Clock clock,long originWall,long originElapsed,
                        List<RestClockLedger.Entry> initial,BooleanSupplier active,RollingRequestPacer requestPacer)throws ClosedPairPolicy.Failure{
        this.clock=clock;this.active=active;this.requestPacer=java.util.Objects.requireNonNull(requestPacer);budget=new RollingRestBudget(clock,originWall,originElapsed,initial);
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
            JSONObject value=PublicRiskReader.read(name,0L,requestPacer.call(deadline,active));
            budget.received(evidence(name,value),deadline,active);
            return new JSONObject().put("kind","risk").put("name",name).put("value",value);
        }
        if(!key.startsWith("period:"))throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        String name=key.substring(7);
        int i=java.util.Arrays.asList(PERIODS).indexOf(name);
        if(i<0)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.RESPONSE);
        long step=STEPS[i],offset="1w".equals(name)?345600000L:0L;
        long end=budget.before(deadline,active,step,offset,true);
        JSONArray pair=new JSONArray();
        for(int page=0;page<2;page++){
            if(page==1&&budget.before(deadline,active,step,offset,false)!=end)throw boundary();
            if(RollingRestBudget.boundary(clock.wall(),step,offset)!=end)throw boundary();
            requireActive();
            JSONObject row=ClosedBarReader.readCandles(name,end,requestPacer.call(deadline,active));
            budget.received(evidence(name,row),deadline,active);
            if((page==0&&row.getLong("requested")-end<RollingRestBudget.settlementFloor(step,offset))||
                row.getLong("end")!=end||RollingRestBudget.boundary(row.getLong("requested"),step,offset)!=end||
                RollingRestBudget.boundary(row.getLong("received"),step,offset)!=end||
                RollingRestBudget.boundary(clock.wall(),step,offset)!=end)throw boundary();
            pair.put(row);
        }
        return new JSONObject().put("kind","period").put("name",name).put("pair",pair);
    }
}
