package expo.modules.btclocalanalysis;
import java.util.List;

public final class RollingVolumeFenceCheck{
    static final long OPEN=1766649600000L, RECEIPT=OPEN+12400L;
    static int passed;
    static void check(boolean ok,String label){
        if(!ok)throw new AssertionError(label);passed++;System.out.println("PASS "+label);
    }
    public static void main(String[] args){
        RollingVolumeFence f=new RollingVolumeFence();
        check(f.ready(OPEN),"no pending incident");
        f.add("1m",OPEN,RECEIPT);
        check(!f.ready(RECEIPT+299999)&&f.ready(RECEIPT+300000),"full five-minute wait");
        var first=f.snapshot();
        check(!f.clear(first,List.of(),List.of()),"missing coordinate cannot clear");
        check(!f.clear(first,List.of("1m:"+OPEN),List.of("1m:"+OPEN)),"duplicate proof cannot clear");
        check(!f.clear(first,List.of("1m:"+(OPEN+60000)),List.of()),"different candle cannot clear");
        f.add("1m",OPEN,RECEIPT+1);
        check(!f.clear(first,List.of("1m:"+OPEN),List.of()),"updated incident rejects stale proof");
        f.add("1m",OPEN+60000,RECEIPT+60000);
        var both=f.snapshot();
        check(!f.clear(both,List.of("1m:"+OPEN),List.of()),"second incident not lost");
        check(f.clear(both,List.of("1m:"+(OPEN+60000)),List.of("1m:"+OPEN))&&f.snapshot().isEmpty(),"all exact coordinates accounted for");
        f.add("1m",OPEN,RECEIPT);
        var restarted=RollingVolumeFence.restore(f.serialize());
        check(!restarted.blocked()&&restarted.snapshot().size()==1&&!restarted.ready(RECEIPT+1),"coordinate-only persistent restart");
        check(!restarted.clear(f.snapshot(),List.of("1m:"+OPEN),List.of()),"cross-instance old receipt rejects");
        check(restarted.clear(restarted.snapshot(),List.of("1m:"+OPEN),List.of()),"current restart proof clears");
        check(RollingVolumeFence.restore("malformed").blocked(),"corrupt persisted fence fails closed");
        check(RollingVolumeFence.restore(OPEN+":"+RECEIPT+","+OPEN+":"+RECEIPT).blocked(),"duplicate persisted coordinates reject");
        f=new RollingVolumeFence();f.add("1m",OPEN+1,RECEIPT);
        check(f.blocked()&&!f.ready(RECEIPT+999999),"unaligned incident fails closed");
        f=new RollingVolumeFence();
        for(int i=0;i<=RollingVolumeFence.MAX;i++)f.add("1m",OPEN+i*60000L,RECEIPT+i*60000L);
        check(f.blocked()&&!f.ready(Long.MAX_VALUE),"bounded overflow blocks; no silent eviction");
        check(RollingVolumeFence.restore("blocked").blocked(),"persisted terminal marker");
        var p=RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.VOLUME,0,500000,0,0);
        check(p!=null&&p.notBefore==800000,"exact known period qualifies only for full fresh attempt");
        // Same opening can refer to distinct period coordinates.
        long half=OPEN-Math.floorMod(OPEN,1800000L), at=half+12000L;
        f=new RollingVolumeFence();f.add("1m",half,at);f.add("30m",half,at);
        check(f.snapshot().size()==2,"identical open different periods retained");
        check(!f.ready(at+300000)&&f.ready(half+1800000),"30m must close even after five minutes");
        var multi=RollingVolumeFence.restore(f.serialize());
        check(!multi.blocked()&&multi.snapshot().size()==2&&!multi.ready(at+300000),"multiperiod persisted on restart");
        check(!multi.clear(multi.snapshot(),List.of("1m:"+half),List.of()),"1m proof cannot clear 30m");
        check(!multi.clear(multi.snapshot(),List.of("1m:"+half,"5m:"+half),List.of()),"wrong period with same open rejected");
        check(multi.clear(multi.snapshot(),List.of("30m:"+half,"1m:"+half),List.of()),"both period coordinates confirmed");
        var legacy=RollingVolumeFence.restore(OPEN+":"+RECEIPT);
        check(!legacy.blocked()&&legacy.snapshot().get(0).period.equals("1m"),"legacy incident migrates as 1m");
        long weekly=OPEN-Math.floorMod(OPEN-345600000L,604800000L);
        f=new RollingVolumeFence();f.add("1w",weekly,weekly+1000L);
        check(!f.blocked()&&!f.ready(weekly+300001L)&&f.ready(weekly+604800000L),"weekly close is mandatory");
        check(RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.VOLUME,0,500000,0,604800000L)==null,"weekly wait does not extend automatic retry budget");
        System.out.println("rolling volume fence checks: "+passed);
    }
}
