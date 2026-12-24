import expo.modules.btclocalanalysis.ClosedPairPolicy;
import java.util.ArrayList;
import java.util.List;

public class ClosedPairPolicyCheck {
    static final long BASE=1_798_023_840_000L;
    static final class Fake implements ClosedPairPolicy.Clock {
        long now;
        Fake(long offset){now=offset;}
        public long wall(){return BASE+now;}
        public long elapsed(){return now;}
        public void sleep(long ms){now+=ms;}
    }
    static void check(boolean value,String label){if(!value)throw new AssertionError(label);}
    static ClosedPairPolicy.Failure failure(ClosedPairPolicy.Reason r){return new ClosedPairPolicy.Failure(r);}
    public static void main(String[] args) throws Exception {
        Fake a=new Fake(1000);
        List<Long> starts=new ArrayList<>();
        int[] n={0};
        var retry=new ClosedPairPolicy(a,95000).read("1m",60000,0,(p,e)->{
            starts.add(a.elapsed());n[0]++;
            if(n[0]==2)throw failure(ClosedPairPolicy.Reason.NETWORK);
            return n[0];
        },()->true);
        check(retry.pages.equals(List.of(3,4))&&retry.requests==4&&retry.reason==null,"retry must discard first pair");
        for(int i=1;i<starts.size();i++)check(starts.get(i)-starts.get(i-1)>=ClosedPairPolicy.REQUEST_GAP_MS,"pace");

        // Pick a clock 2 seconds before a minute boundary; the second request
        // must not go out for the old minute, and the replacement is wholly new.
        Fake b=new Fake(60000-Math.floorMod(BASE,60000)-2000);
        List<Long> ends=new ArrayList<>();
        var boundary=new ClosedPairPolicy(b,b.elapsed()+95000).read("1m",60000,0,(p,e)->{ends.add(e);return e;},()->true);
        check(boundary.pages.size()==2&&ends.size()==3&&ends.get(1)>ends.get(0)&&ends.get(1).equals(ends.get(2)),"boundary pair replacement");

        Fake c=new Fake(1000);var limited=new ClosedPairPolicy(c,95000).read("1m",60000,0,(p,e)->{throw failure(ClosedPairPolicy.Reason.RATE_LIMIT);},()->true);
        check(limited.requests==1&&limited.pages.isEmpty()&&limited.reason==ClosedPairPolicy.Reason.RATE_LIMIT,"429 stops retry");
        Fake d=new Fake(1000);var longer=new ClosedPairPolicy(d,95000).read("5m",300000,0,(p,e)->{throw failure(ClosedPairPolicy.Reason.NETWORK);},()->true);
        check(longer.requests==1&&longer.pages.isEmpty(),"no retry other periods");
        Fake f=new Fake(1000);var malformed=new ClosedPairPolicy(f,95000).read("1m",60000,0,(p,e)->{throw failure(ClosedPairPolicy.Reason.RESPONSE);},()->true);
        check(malformed.requests==1&&malformed.pages.isEmpty(),"no retry invalid response");
        Fake g=new Fake(1000);var deadline=new ClosedPairPolicy(g,2000).read("1m",60000,0,(p,e)->1,()->true);
        check(deadline.requests==1&&deadline.pages.isEmpty()&&deadline.reason==ClosedPairPolicy.Reason.DEADLINE,"deadline blocks partial");
        Fake h=new Fake(1000);var cancelled=new ClosedPairPolicy(h,95000).read("1m",60000,0,(p,e)->1,()->false);
        check(cancelled.requests==0&&cancelled.pages.isEmpty()&&cancelled.reason==ClosedPairPolicy.Reason.CANCELLED,"cancel blocks calls");
        Fake j=new Fake(1000);var failsTwice=new ClosedPairPolicy(j,95000).read("1m",60000,0,(p,e)->{throw failure(ClosedPairPolicy.Reason.NETWORK);},()->true);
        check(failsTwice.requests==2&&failsTwice.pages.isEmpty()&&failsTwice.reason==ClosedPairPolicy.Reason.NETWORK,"bounded retry");
        Fake k=new Fake(1000);List<Long> shared=new ArrayList<>();
        var both=new ClosedPairPolicy(k,95000);
        check(both.read("5m",300000,0,(p,e)->{shared.add(k.elapsed());return 1;},()->true).reason==null,"metadata follows pair");
        check(both.readOne("contracts",(p,e)->{shared.add(k.elapsed());return 1;},()->true).reason==null,"metadata read");
        check(both.read("1m",60000,0,(p,e)->{shared.add(k.elapsed());return 1;},()->true).reason==null,"minute after metadata");
        for(int i=1;i<shared.size();i++)check(shared.get(i)-shared.get(i-1)>=ClosedPairPolicy.REQUEST_GAP_MS,"shared pacing");
        var failed=both.readOne("fundingRate",(p,e)->{throw failure(ClosedPairPolicy.Reason.RATE_LIMIT);},()->true);
        check(failed.requests==1&&failed.pages.isEmpty()&&failed.reason==ClosedPairPolicy.Reason.RATE_LIMIT,"single no retry");
        var stopped=both.readOne("premiumIndex",(p,e)->1,()->false);
        check(stopped.requests==0&&stopped.reason==ClosedPairPolicy.Reason.CANCELLED,"metadata cancel");
        // A device returned a limit at 15:40:15 JST. Do not assume a
        // particular wire code from the screenshot: verify all supported codes.
        check(ClosedPairPolicy.rateDelay(null,null,BASE)==300000L,"five-minute fallback");
        check(ClosedPairPolicy.rateDelay("120",null,BASE)==300000L,"never shorten five minutes");
        check(ClosedPairPolicy.rateDelay("450",null,BASE)==450000L,"longer Retry-After");
        check(ClosedPairPolicy.rateDelay("nonsense",null,BASE)==300000L,"invalid header fails safe");
        check(ClosedPairPolicy.rateDelay("99999999999999999999",null,BASE)==Long.MAX_VALUE,"overflow cannot shorten");
        String laterHeader=java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME.format(
            java.time.Instant.ofEpochMilli(BASE+600000L).atZone(java.time.ZoneOffset.UTC));
        check(ClosedPairPolicy.rateDelay(laterHeader,null,BASE)==600000L,"Retry-After date");
        String msg="Rate limit exceeded. Please retry after "+(BASE+420000L)+" (in 420s).";
        check(ClosedPairPolicy.rateDelay("310",msg,BASE)==420000L,"documented response countdown");
        check(ClosedPairPolicy.cooldownUntil(1000,0,1)==301000L,"monotonic lower bound");
        check(ClosedPairPolicy.cooldownUntil(1000,999999,300000)==999999L,"never shorten previous block");
        check(ClosedPairPolicy.cooldownUntil(1000,0,Long.MAX_VALUE)==Long.MAX_VALUE,"saturate endpoint deadline");
        check(ClosedPairPolicy.restoreCooldown(2000,4,4,301000,300000)==301000,"same boot restore");
        check(ClosedPairPolicy.restoreCooldown(400000,4,4,301000,300000)==301000,"same boot expiry");
        check(ClosedPairPolicy.restoreCooldown(1000,5,4,301000,300000)==301000,"new boot conservatively rearm");
        check(ClosedPairPolicy.restoreCooldown(1000,-1,-1,301000,450000)==451000,"unknown boot rearm");
        check(ClosedPairPolicy.restoreCooldown(1000,5,4,0,0)==0,"no historical limit");
        check(ClosedPairPolicy.restoreCooldown(1000,5,4,301000,0)==301000,"partial persistence fails closed");
        check(ClosedPairPolicy.restoreCooldown(1000,-1,4,Long.MAX_VALUE,Long.MAX_VALUE)==Long.MAX_VALUE,"restore saturated");
        for(String code:List.of("HTTP 418","HTTP 429","100410")){
            Fake lc=new Fake(1000);var stop=new ClosedPairPolicy(lc,95000).read("1m",60000,0,(p,e)->{
                throw ClosedPairPolicy.rateLimit(code,"450",msg,BASE);
            },()->true);
            check(stop.requests==1&&stop.pages.isEmpty()&&stop.reason==ClosedPairPolicy.Reason.RATE_LIMIT
                &&stop.cooldownMs==450000L&&stop.limitCode.equals(code)&&stop.rateLabel("1m").contains(code),"precise limit and no retry "+code);
        }
        Fake partial=new Fake(1000);int[] count={0};
        var discard=new ClosedPairPolicy(partial,95000).read("1m",60000,0,(p,e)->{
            if(++count[0]==2)throw ClosedPairPolicy.rateLimit("100410",null,null,BASE);
            return 1;
        },()->true);
        check(discard.requests==2&&discard.pages.isEmpty()&&discard.cooldownMs==300000L,"partial pair discarded");
        Fake metadata=new Fake(1000);
        var meta=new ClosedPairPolicy(metadata,95000).readOne("fundingRate",(p,e)->{
            throw ClosedPairPolicy.rateLimit("HTTP 429","601",null,BASE);
        },()->true);
        check(meta.requests==1&&meta.pages.isEmpty()&&meta.cooldownMs==601000L&&meta.rateLabel("fundingRate").contains("11分钟"),"metadata honors wait");
        System.out.println("Rate limit: 15 checks passed; no retries, five-minute minimum, Retry-After and bounded error code.");
        // Device receipt 21:41:51 JST: 15m business code 100410.
        // Exercise every possible failure position in the actual collection order.
        String[] periods={"1w","1d","4h","1h","30m","15m","5m","1m"};
        long[] steps={604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L,60000L};
        long safe=BASE-Math.floorMod(BASE,300000L)+8000-BASE;
        for(int failAt=0;failAt<=19;failAt++){
            final int failing=failAt; Fake c0=new Fake(safe);
            var policy=new ClosedPairPolicy(c0,c0.elapsed()+95000);
            var times=new ArrayList<Long>();
            ClosedPairPolicy.Reader<Integer> reader=(period,end)->{
                times.add(c0.elapsed());
                if(times.size()==failing)throw ClosedPairPolicy.rateLimit("100410",null,null,c0.wall());
                c0.sleep(1400);
                return times.size();
            };
            ClosedPairPolicy.Result<Integer> r=null;
            for(int i=0;i<periods.length;i++){
                if(i==7){
                    for(String name:List.of("contracts","premiumIndex","fundingRate")){
                        r=policy.readOne(name,reader,()->true);
                        if(r.reason!=null)break;
                    }
                    if(r.reason!=null)break;
                }
                r=policy.read(periods[i],steps[i],i==0?345600000L:0L,reader,()->true);
                if(r.reason!=null)break;
            }
            check(times.size()==(failAt==0?19:failAt),"stop at precise call "+failAt);
            check(policy.attempts()==times.size(),"receipt attempts");
            check(r!=null&&(failAt==0?r.reason==null:r.reason==ClosedPairPolicy.Reason.RATE_LIMIT&&r.pages.isEmpty()),"full schedule result");
            for(int i=1;i<times.size();i++)check(times.get(i)-times.get(i-1)>=3500,"new 3.5s minimum");
            for(long t:times)check(times.stream().filter(v->v>=t&&v<t+10000).count()<=3,"rolling 10s peak at most three");
        }
        var safeHint=ClosedPairPolicy.rateLimit("100410",null,"untrusted",BASE,"0","1500");
        check(safeHint.quotaHint.equals("额度余量 0 · 窗口毫秒 1500"),"bounded quota diagnostic");
        var badHint=ClosedPairPolicy.rateLimit("100410",null,"untrusted",BASE,"token-not-a-number","9999999999999999");
        check(badHint.quotaHint.equals("额度余量 未知 · 窗口毫秒 未知"),"invalid quota fields not echoed");
        System.out.println("19 synthetic full-capture request positions: one positive 19-call path, 19 exact 100410 stops, max 3 starts/10s, no retry.");

        // The official docs expose remaining quota and remaining window
        // milliseconds. Success with explicit zero must NOT cause one more
        // request just to learn whether the exchange has blocked us.
        var quota=new ClosedPairPolicy.QuotaGuard();
        quota.observeSuccess(null,null,1000);
        quota.observeSuccess("not numeric","10000",1000);
        quota.observeSuccess("1","10000",1000);
        check(quota.remaining(1001)==0,"absent/positive advice is not an authorization change");
        quota.observeSuccess("0","4000",1000);
        check(quota.remaining(1000)==5000,"reset plus safety margin");
        quota.observeSuccess("5","1",2000);
        quota.observeSuccess("0","1",2000);
        check(quota.remaining(2000)==4000,"later advice never shortens hold");
        try{quota.requireReady(5999);throw new AssertionError("zero quota request");}
        catch(ClosedPairPolicy.Failure e){check(e.reason==ClosedPairPolicy.Reason.QUOTA_WAIT&&e.cooldownMs==1&&e.limitCode.equals("Remain=0"),"preemptive block is not HTTP limit");}
        quota.requireReady(6000);
        var fallbackQuota=new ClosedPairPolicy.QuotaGuard();
        fallbackQuota.observeSuccess("0",null,1000);
        check(fallbackQuota.remaining(1000)==11000,"unknown reset uses full IP window and safety margin");
        var hugeQuota=new ClosedPairPolicy.QuotaGuard();
        hugeQuota.observeSuccess("0","999999999999999999999999999",1000);
        check(hugeQuota.remaining(1000)==Long.MAX_VALUE-1000,"quota expiry saturates");
        Fake exhausted=new Fake(1000);var guard=new ClosedPairPolicy.QuotaGuard();int[] actualCalls={0};
        var result=new ClosedPairPolicy(exhausted,95000).read("1m",60000,0,(p,e)->{
            guard.requireReady(exhausted.elapsed());actualCalls[0]++;
            guard.observeSuccess("0","10000",exhausted.elapsed());return 7;
        },()->true);
        check(actualCalls[0]==1&&result.pages.isEmpty()&&result.reason==ClosedPairPolicy.Reason.QUOTA_WAIT
            &&result.rateLabel("1m").contains("Remain=0"),"no second HTTP call or replacement pair");
        var noMeta=new ClosedPairPolicy(exhausted,95000).readOne("contracts",(p,e)->{
            guard.requireReady(exhausted.elapsed());actualCalls[0]++;return 8;
        },()->true);
        check(actualCalls[0]==1&&noMeta.reason==ClosedPairPolicy.Reason.QUOTA_WAIT,"pause applies across local analysis routes");
        System.out.println("Quota advice: zero remaining proactively blocks network reads, partial pair discarded, reset honored, unknown and overflow tested.");
        // The phone finished at 09:20:07 after reading 5m before the
        // 09:20 close. Any start within the last 95 seconds is deferred.
        long aligned=BASE-Math.floorMod(BASE,300000L);
        check(ClosedPairPolicy.liveWindowDelay(aligned+204999)==0,"safe window");
        check(ClosedPairPolicy.liveWindowDelay(aligned+205000)==97000,"exact deadline boundary");
        check(ClosedPairPolicy.liveWindowDelay(aligned+299999)==2001,"near close");
        check(ClosedPairPolicy.liveWindowDelay(aligned)==2000,"settlement");
        Fake window=new Fake(aligned-BASE+250000);
        check(ClosedPairPolicy.awaitLiveWindow(window,()->true)&&window.wall()==aligned+302000,"defer without network");
        check(ClosedPairPolicy.liveWindowDelay(window.wall())==0,"deferred start in safe window");
        Fake abort=new Fake(aligned-BASE+299000);
        long initial=abort.elapsed();
        check(!ClosedPairPolicy.awaitLiveWindow(abort,()->abort.elapsed()-initial<500)&&abort.elapsed()-initial==500,"cancel during wait");
        Fake drift=new Fake(aligned-BASE+299000);
        ClosedPairPolicy.Clock jumping=new ClosedPairPolicy.Clock(){
            public long elapsed(){return drift.elapsed();}
            public long wall(){return drift.wall()+(drift.elapsed()>aligned-BASE+299000?1000:0);}
            public void sleep(long n){drift.sleep(n);}
        };
        check(!ClosedPairPolicy.awaitLiveWindow(jumping,()->true),"clock adjustment fails closed");
        for(long phase=0;phase<300000;phase+=137){
            long wall=aligned+phase,start=wall+ClosedPairPolicy.liveWindowDelay(wall);
            check(Math.floorDiv(start,300000)==Math.floorDiv(start+94999,300000),"safe capture interval");
        }
        System.out.println("Live 5m boundary: all 2190 start positions, settle, cancellation and clock jump checks passed.");
        System.out.println("Closed pair policy: 8 original plus metadata shared pacing, cancellation and no-retry checks passed; two fresh successes required, no partial reuse, paced, 429/invalid/deadline/cancel fail closed.");
    }
}
