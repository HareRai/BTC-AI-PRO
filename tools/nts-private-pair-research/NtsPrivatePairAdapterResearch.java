package expo.modules.btclocalanalysis;

import java.math.BigDecimal;
import java.util.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Local prospective native adapter. It never publishes, commits, creates
 * a ticket or returns a private ticket to a UI. A real integration must
 * bind proven native clock-stamp pairs and the actual source/current ACK
 * to this one-use receipt. No synthetic fallback in this class. */
final class NtsPrivatePairAdapterResearch {
    private static final int CAP=240000;
    private static void require(boolean ok){if(!ok)throw new IllegalArgumentException("private pair refused");}
    static final class Stamp {
        final long low,high;
        Stamp(long a,long b){require(a>0&&b>=a);low=a;high=b;}
        @Override public boolean equals(Object x){return x instanceof Stamp&&((Stamp)x).low==low&&((Stamp)x).high==high;}
        @Override public int hashCode(){return Objects.hash(low,high);}
    }
    private static Set<String> keys(JSONObject o){
        Set<String> r=new HashSet<>();Iterator<String> k=o.keys();while(k.hasNext())r.add(k.next());return r;
    }
    private static long integer(JSONObject o,String k)throws JSONException{
        Object v=o.get(k);require(v instanceof Integer||v instanceof Long);return ((Number)v).longValue();
    }
    private static BigDecimal decimal(JSONObject o,String k)throws JSONException{
        Object v=o.get(k);require(v instanceof String||v instanceof Number);return new BigDecimal(o.getString(k));
    }
    private static boolean eq(Object a,Object b)throws JSONException{
        if(a instanceof JSONObject&&b instanceof JSONObject){
            JSONObject x=(JSONObject)a,y=(JSONObject)b;if(!keys(x).equals(keys(y)))return false;
            for(String k:keys(x))if(!eq(x.get(k),y.get(k)))return false;
            return true;
        }
        if(a instanceof JSONArray&&b instanceof JSONArray){
            JSONArray x=(JSONArray)a,y=(JSONArray)b;if(x.length()!=y.length())return false;
            for(int i=0;i<x.length();i++)if(!eq(x.get(i),y.get(i)))return false;
            return true;
        }
        // Match the exact JSON scalar type and value. A stricter rejection
        // than Python's equality is acceptable; never relax evidence.
        return a==b||a!=null&&b!=null&&a.getClass()==b.getClass()&&a.equals(b);
    }
    private static void coordinate(JSONObject a,JSONObject b,String k,Set<Stamp> stamps,boolean mustProve)throws JSONException{
        long x=integer(a,k),y=integer(b,k);require(x>0&&y>0&&(!mustProve&&x==y||stamps.contains(new Stamp(x,y))));
        a.remove(k);b.remove(k);
    }
    private static void checkPair(JSONObject x,JSONObject y,Set<Stamp> stamps,Stamp observed)throws JSONException{
        Set<String> K=new HashSet<>(Arrays.asList("at","ticket","limits","quote"));
        require(keys(x).equals(K)&&keys(y).equals(K));
        JSONObject a=new JSONObject(x.toString()),b=new JSONObject(y.toString());
        require(integer(a,"at")==observed.low&&integer(b,"at")==observed.high);
        a.remove("at");b.remove("at");
        JSONObject t=a.getJSONObject("ticket"),u=b.getJSONObject("ticket");
        require(integer(t,"created")==observed.low&&integer(u,"created")==observed.high);
        require(observed.high<=Long.MAX_VALUE-2000&&integer(t,"next_check")==observed.low+2000&&integer(u,"next_check")==observed.high+2000);
        t.remove("created");u.remove("created");t.remove("next_check");u.remove("next_check");
        coordinate(t,u,"available",stamps,false);
        coordinate(t.getJSONObject("contract"),u.getJSONObject("contract"),"checked",stamps,true);
        JSONObject e=t.getJSONObject("evidence"),f=u.getJSONObject("evidence");
        require(keys(e).equals(keys(f)));
        for(String k:keys(e))coordinate(e.getJSONObject(k),f.getJSONObject(k),"available",stamps,false);
        require(eq(a,b));
    }
    private static final class Leg {
        final String ticket;
        final LocalPublicationGate.Limits limits;
        final long at,marketTime;
        Leg(JSONObject body,JSONObject selectedRisk)throws JSONException{
            JSONObject t=body.getJSONObject("ticket"),q=body.getJSONObject("quote"),c=body.getJSONObject("limits");
            at=integer(body,"at");marketTime=integer(q,"time");
            require("BTC-USDT".equals(q.getString("symbol"))&&"BTC-USDT".equals(t.getString("symbol"))&&
                "BingX".equals(t.getString("exchange"))&&"BingX WS".equals(t.getString("source"))&&
                integer(t,"market_time")==marketTime&&integer(t,"created")==at&&decimal(t,"price").compareTo(decimal(q,"price"))==0);
            // Original ClosedAnalysisPane.rehearseRolling limits, unmodified.
            BigDecimal capital=decimal(selectedRisk,"capital");
            BigDecimal budget=decimal(selectedRisk,"cap").min(capital.multiply(decimal(selectedRisk,"risk")).divide(new BigDecimal("100")));
            BigDecimal notional=decimal(selectedRisk,"notional").min(capital.multiply(decimal(selectedRisk,"leverage")));
            long maxActive=integer(selectedRisk,"max_active");
            require(maxActive>=1&&maxActive<=6&&budget.compareTo(decimal(c,"budget"))==0&&notional.compareTo(decimal(c,"notional"))==0&&maxActive==integer(c,"max_active"));
            limits=new LocalPublicationGate.Limits(budget,notional,(int)maxActive);
            ticket=t.toString();
        }
    }
    /** Private receipt is bound to the exact immutable native current object;
     * never re-use it for a different callback, epoch, source or ACK. */
    static final class Receipt {
        private final NtsProductEpochFenceResearch.Current current;
        private Leg lower,upper;
        private Receipt(NtsProductEpochFenceResearch.Current current,Leg a,Leg b){this.current=current;lower=a;upper=b;}
        private synchronized Leg[] take(NtsProductEpochFenceResearch.Current c){
            Leg[] pair=lower==null||upper==null||c!=current?null:new Leg[]{lower,upper};
            lower=upper=null;return pair;
        }
        synchronized void revoke(){lower=upper=null;}
    }
    static Receipt accept(String exactNativeOnlyRaw,String explicitRisk,
                          NtsProductEpochFenceResearch fence,NtsProductEpochFenceResearch.Current current,
                          Set<Stamp> provenNativeStamps,Stamp observed,BooleanSupplier sourceAckFresh)throws JSONException{
        require(exactNativeOnlyRaw!=null&&exactNativeOnlyRaw.length()<=CAP&&explicitRisk!=null&&explicitRisk.length()<=4096&&!explicitRisk.isEmpty());
        require(fence!=null&&current!=null&&provenNativeStamps!=null&&observed!=null&&fence.guard(current,sourceAckFresh));
        JSONArray arr=new JSONArray(exactNativeOnlyRaw);require(arr.length()==2);
        JSONObject a=arr.getJSONObject(0),b=arr.getJSONObject(1),profile=new JSONObject(explicitRisk);
        checkPair(a,b,new HashSet<>(provenNativeStamps),observed);
        Leg low=new Leg(a,profile),high=new Leg(b,profile);
        require(low.marketTime==high.marketTime&&fence.guard(current,sourceAckFresh));
        return new Receipt(current,low,high);
    }
    private static NtsDualRollbackCoordinatorResearch.Outcome convert(LocalStrategyJournal.Rehearsal r){
        return r==LocalStrategyJournal.Rehearsal.ACCEPTED?NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED:
            r==LocalStrategyJournal.Rehearsal.DENIED?NtsDualRollbackCoordinatorResearch.Outcome.DENIED:NtsDualRollbackCoordinatorResearch.Outcome.STALE;
    }
    static NtsDualRollbackCoordinatorResearch.Verdict rehearse(Receipt receipt,
                          NtsProductEpochFenceResearch fence,NtsProductEpochFenceResearch.Current current,
                          BooleanSupplier actualNativeFresh,LocalStrategyJournal journal){
        if(receipt==null)return NtsDualRollbackCoordinatorResearch.Verdict.STALE;
        Leg[] p=receipt.take(current); // one use even when the proof is stale
        if(p==null||fence==null||journal==null)return NtsDualRollbackCoordinatorResearch.Verdict.STALE;
        return NtsDualRollbackCoordinatorResearch.run(fence,current,actualNativeFresh,
            active->convert(journal.rehearseCurrent(p[0].ticket,p[0].limits,p[0].at,active)),
            active->convert(journal.rehearseCurrent(p[1].ticket,p[1].limits,p[1].at,active)));
    }
    private NtsPrivatePairAdapterResearch(){}
}
