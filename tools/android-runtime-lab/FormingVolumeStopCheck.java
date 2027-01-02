import expo.modules.btclocalanalysis.FormingVolumeStop;
import expo.modules.btclocalanalysis.ClosedPairPolicy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
public final class FormingVolumeStopCheck {
    static final long AT=1798143722000L;
    static final Map<String,Long> STEPS=Map.of("1m",60000L,"5m",300000L,"15m",900000L,
        "30m",1800000L,"1h",3600000L,"4h",14400000L,"1d",86400000L,"1w",604800000L);
    static long boundary(String p,long t){long o="1w".equals(p)?345600000L:0L;return Math.floorDiv(t-o,STEPS.get(p))*STEPS.get(p)+o;}
    static void check(boolean b,String label){if(!b)throw new AssertionError(label);}
    public static void main(String[] args)throws Exception{
        int checks=0;
        for(String p:STEPS.keySet()){
            long b=boundary(p,AT),t=b+1000L;
            FormingVolumeStop g=new FormingVolumeStop();
            g.observe(p,b,"10.0",t,665);
            g.observe(p,b,"10.000",t,666);
            check(g.failure()==null,p+" equality");checks++;
            g.observe(p,b,"10.0001",t,667);
            check(g.failure()==null,p+" increase");checks++;
            check(g.regression()==null,p+" healthy stream exposes no failure receipt");checks++;
            g.observe(p,b,"9.99",t,668);
            check(g.failure()!=null&&g.failure().contains(p)&&g.failure().contains("668"),p+" regression");checks++;
            String first=g.failure();
            FormingVolumeStop.Regression evidence=g.regression();
            check(evidence.affectedPeriod().equals(p)&&evidence.affectedOpen()==b&&evidence.receivedWall()==t,p+" exact affected coordinate");checks++;
            check(evidence.affectedMinuteOpen()==("1m".equals(p)?b:0L),p+" legacy one-minute diagnostic remains scoped");checks++;
            String receipt=evidence.receipt();
            check(receipt.equals("BTC-USDT/"+p+" 开盘T="+b
                +"\n前帧 #667 接收ms="+t+" v=10.0001"
                +"\n异常帧 #668 接收ms="+t+" v=9.99"),p+" exact public-field diagnostic");checks++;
            g.observe(p,b,"20",t,669);
            check(g.failure().equals(first),p+" no later recovery");checks++;
            check(g.regression()==evidence&&g.regression().receipt().equals(receipt),p+" immutable first evidence");checks++;
            check(new FormingVolumeStop().regression()==null,p+" no leakage to a fresh lifetime");checks++;
            FormingVolumeStop fresh=new FormingVolumeStop();
            fresh.observe(p,b,"10",t,665);
            fresh.observe(p,b,"0",b+STEPS.get(p),666);
            check(fresh.failure()==null,p+" ignore previously closed");checks++;
            fresh.observe(p,b+STEPS.get(p),"0.01",b+STEPS.get(p)+1000,667);
            check(fresh.failure()==null,p+" new candle smaller volume");checks++;
            fresh.observe(p,b+STEPS.get(p),"0",b+STEPS.get(p)+1000,668);
            check(fresh.failure()!=null,p+" zero decrease");checks++;
            FormingVolumeStop malformed=new FormingVolumeStop();
            malformed.observe(p,b,"10",t,665);
            for(String v:new String[]{"NaN","Infinity","-1","1E-1000000","1E+1000000","not a number"})malformed.observe(p,b,v,t,666);
            malformed.observe(p,b+1,"0",t,666);
            malformed.observe(p,b+STEPS.get(p),"0",t,666);
            malformed.observe("ETH",b,"0",t,666);
            check(malformed.failure()==null,p+" fail-only hint defers malformed rows to original parser");checks++;
            check(malformed.regression()==null,p+" no fabricated diagnostic from malformed rows");checks++;
            malformed.observe(p,b,"9",t,667);
            check(malformed.failure()!=null,p+" malformed never overwrites prior");checks++;
            check(malformed.regression().receipt().contains("前帧 #665 接收ms="+t+" v=10"),p+" previous valid value retained");checks++;
        }
        long minute=boundary("1m",AT);
        FormingVolumeStop precise=new FormingVolumeStop();
        String big="1."+"9".repeat(126),small="1."+"8".repeat(126);
        precise.observe("1m",minute,big,minute+1,100);
        precise.observe("1m",minute,small,minute+2,100);
        String exact=precise.regression().receipt();
        check(exact.contains("前帧 #100 接收ms="+(minute+1)+" v="+big)&&
            exact.contains("异常帧 #100 接收ms="+(minute+2)+" v="+small),"full precision with repeat frame number");checks++;
        check(exact.length()<450,"diagnostic bounded, no raw payload");checks++;
        FormingVolumeStop scientific=new FormingVolumeStop();
        scientific.observe("1m",minute,"+1.00E+1",minute+1,1);
        scientific.observe("1m",minute,"9.00",minute+2,2);
        check(scientific.regression().receipt().contains("v=10.0")&&scientific.regression().receipt().contains("v=9.00"),"canonical exact decimal, no raw untrusted text");checks++;
        FormingVolumeStop fail=new FormingVolumeStop();
        final long[] elapsed={0};
        ClosedPairPolicy.Clock clock=new ClosedPairPolicy.Clock(){public long wall(){return AT+elapsed[0];}public long elapsed(){return elapsed[0];}public void sleep(long d){elapsed[0]+=d;}};
        var sampler=new ClosedPairPolicy(clock,95000);
        int[] calls={0};
        var pair=sampler.read("5m",300000,0,(p,b)->{
            calls[0]++;fail.observe("1h",boundary("1h",clock.wall()),"10",clock.wall(),665);
            fail.observe("1h",boundary("1h",clock.wall()),"9",clock.wall(),666);return 1;
        },()->fail.failure()==null);
        check(pair.pages.isEmpty()&&pair.reason==ClosedPairPolicy.Reason.CANCELLED&&calls[0]==1,"cancel in-flight pair and discard response");checks++;
        var risk=sampler.readOne("contracts",(p,b)->++calls[0],()->fail.failure()==null);
        check(risk.pages.isEmpty()&&risk.reason==ClosedPairPolicy.Reason.CANCELLED&&calls[0]==1,"zero next risk calls");checks++;
        if(args.length>0){
            FormingVolumeStop actual=new FormingVolumeStop();int n=0;
            for(String line:Files.readAllLines(Path.of(args[0]))){
                String[] v=line.split("\t");
                actual.observe(v[0],Long.parseLong(v[1]),v[2],Long.parseLong(v[3]),Integer.parseInt(v[4]));n++;
            }
            check(actual.failure()==null,"actual public WS clean sample must not be falsely cancelled");
            System.out.println("Public clean replay rows: "+n+" (WS-only, not admission).");
        }
        System.out.println("Forming-volume fail-only guard: "+checks+" synthetic checks passed.");
    }
}
