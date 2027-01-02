import expo.modules.btclocalanalysis.ClosedPairPolicy;
import expo.modules.btclocalanalysis.LiveReadGate;

/** Pure fake clock + actual serial sampler; no socket, network or credentials. */
public final class LiveReadGateCheck {
    static final long BASE=1798023840000L;
    static final class Fake implements ClosedPairPolicy.Clock {
        long elapsed,offset;
        public long wall(){return BASE+elapsed+offset;}
        public long elapsed(){return elapsed;}
        public void sleep(long ms){elapsed+=ms;}
        void at(long ms){elapsed=ms;}
    }
    static void verify(boolean b,String label){if(!b)throw new AssertionError(label);}
    static boolean frame(Fake f,LiveReadGate g,long at,boolean ack,boolean ping){
        f.at(at);
        if(!g.check(f.wall(),f.elapsed()))return false;
        if(ack)g.acknowledge();
        if(ping)g.heartbeat();
        return true;
    }
    static void zeroReads(Fake f,LiveReadGate g,String label)throws Exception{
        int[] calls={0};
        var sampler=new ClosedPairPolicy(f,95000);
        var bars=sampler.read("5m",300000,0,(p,e)->++calls[0],()->g.ready(f.wall(),f.elapsed()));
        var risk=sampler.readOne("contracts",(p,e)->++calls[0],()->g.ready(f.wall(),f.elapsed()));
        verify(calls[0]==0&&bars.requests==0&&risk.requests==0&&bars.pages.isEmpty()&&risk.pages.isEmpty()
            &&bars.reason==ClosedPairPolicy.Reason.CANCELLED&&risk.reason==ClosedPairPolicy.Reason.CANCELLED,label);
    }
    public static void main(String[] args)throws Exception{
        Fake f=new Fake();LiveReadGate g=new LiveReadGate(f.wall(),f.elapsed());
        // Old native gate was ping && allAck irrespective of elapsed time; at
        // 21s it would be true though the independent replay rejects the ack.
        verify(frame(f,g,10000,false,true),"early heartbeat accepted");
        verify(!frame(f,g,21000,true,false),"late ninth ack rejected");
        verify(g.failure().contains("20秒"),"late ack reason");
        zeroReads(f,g,"late ack: zero bar and public risk requests");
        verify(!frame(f,g,21001,true,true),"later good-looking data cannot recover invalid session");

        Fake t=new Fake();LiveReadGate timely=new LiveReadGate(t.wall(),t.elapsed());
        verify(frame(t,timely,20000,true,false),"ack exactly at 20 seconds");
        verify(!timely.ready(t.wall(),t.elapsed()),"no Ping still not ready");
        verify(frame(t,timely,25000,false,true),"first Ping at 25s after timely ack");
        verify(timely.ready(t.wall(),t.elapsed()),"inclusive boundary accepted");
        int[] sent={0};
        var accepted=new ClosedPairPolicy(t,95000).readOne("contracts",(p,e)->++sent[0],()->timely.ready(t.wall(),t.elapsed()));
        verify(accepted.reason==null&&sent[0]==1,"timely ack and Ping allow metadata");
        t.at(50000);verify(timely.ready(t.wall(),t.elapsed()),"25s inclusive from last heartbeat");
        t.at(50001);zeroReads(t,timely,"heartbeat missing after 25s");
        verify(timely.failure().contains("25秒"),"heartbeat reason");

        Fake noPing=new Fake();LiveReadGate waiting=new LiveReadGate(noPing.wall(),noPing.elapsed());
        verify(frame(noPing,waiting,19999,true,false),"early ack");
        verify(!frame(noPing,waiting,25001,false,true),"late first heartbeat blocked before accepting it");
        zeroReads(noPing,waiting,"late first Ping: no reads");

        Fake next=new Fake();LiveReadGate gap=new LiveReadGate(next.wall(),next.elapsed());
        verify(frame(next,gap,0,true,true),"initial complete");
        next.at(24000);int[] count={0};
        var pair=new ClosedPairPolicy(next,95000).read("5m",300000,0,(p,e)->++count[0],()->gap.ready(next.wall(),next.elapsed()));
        verify(count[0]==1&&pair.requests==1&&pair.pages.isEmpty()&&pair.reason==ClosedPairPolicy.Reason.CANCELLED,
            "heartbeat expiry during paced wait blocks second request and discards first page");
        zeroReads(next,gap,"no metadata request after heartbeat expiry");

        Fake renewed=new Fake();LiveReadGate good=new LiveReadGate(renewed.wall(),renewed.elapsed());
        verify(frame(renewed,good,100,true,true),"early complete");
        verify(frame(renewed,good,24999,false,true),"renewed heartbeat");
        renewed.at(26000);verify(good.ready(renewed.wall(),renewed.elapsed()),"latest heartbeat replaces initial one");
        renewed.offset=501;zeroReads(renewed,good,"clock shift >500ms: zero reads");
        verify(good.failure().contains("时钟"),"clock anomaly reason");

        // Opening a later new socket is the only reset; no carryover.
        Fake other=new Fake();other.at(40000);
        LiveReadGate separate=new LiveReadGate(other.wall(),other.elapsed());
        verify(frame(other,separate,41000,true,true)&&separate.ready(other.wall(),other.elapsed()),
            "deadlines measured from socket open rather than click time");
        System.out.println("Live preread gate: late ack / first and recurring heartbeat deadlines, zero REST, pair discard, clock shift, timely later Ping, inclusive boundaries and new socket passed (synthetic).");
    }
}
