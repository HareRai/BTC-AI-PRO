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
        f.add(OPEN,RECEIPT);
        check(!f.ready(RECEIPT+299999)&&f.ready(RECEIPT+300000),"full five-minute wait");
        var first=f.snapshot();
        check(!f.clear(first,List.of(),List.of()),"missing coordinate cannot clear");
        check(!f.clear(first,List.of(OPEN),List.of(OPEN)),"duplicate proof cannot clear");
        check(!f.clear(first,List.of(OPEN+60000),List.of()),"different candle cannot clear");
        f.add(OPEN,RECEIPT+1);
        check(!f.clear(first,List.of(OPEN),List.of()),"updated incident rejects stale proof");
        f.add(OPEN+60000,RECEIPT+60000);
        var both=f.snapshot();
        check(!f.clear(both,List.of(OPEN),List.of()),"second incident not lost");
        check(f.clear(both,List.of(OPEN+60000),List.of(OPEN))&&f.snapshot().isEmpty(),"all exact coordinates accounted for");
        f.add(OPEN,RECEIPT);
        var restarted=RollingVolumeFence.restore(f.serialize());
        check(!restarted.blocked()&&restarted.snapshot().size()==1&&!restarted.ready(RECEIPT+1),"coordinate-only persistent restart");
        check(!restarted.clear(f.snapshot(),List.of(OPEN),List.of()),"cross-instance old receipt rejects");
        check(restarted.clear(restarted.snapshot(),List.of(OPEN),List.of()),"current restart proof clears");
        check(RollingVolumeFence.restore("malformed").blocked(),"corrupt persisted fence fails closed");
        check(RollingVolumeFence.restore(OPEN+":"+RECEIPT+","+OPEN+":"+RECEIPT).blocked(),"duplicate persisted coordinates reject");
        f=new RollingVolumeFence();f.add(OPEN+1,RECEIPT);
        check(f.blocked()&&!f.ready(RECEIPT+999999),"unaligned incident fails closed");
        f=new RollingVolumeFence();
        for(int i=0;i<=RollingVolumeFence.MAX;i++)f.add(OPEN+i*60000L,RECEIPT+i*60000L);
        check(f.blocked()&&!f.ready(Long.MAX_VALUE),"bounded overflow blocks; no silent eviction");
        check(RollingVolumeFence.restore("blocked").blocked(),"persisted terminal marker");
        var p=RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.VOLUME_1M,0,500000,0,0);
        check(p!=null&&p.notBefore==800000,"exact known 1m qualifies only for full fresh attempt");
        System.out.println("rolling volume fence checks: "+passed);
    }
}
