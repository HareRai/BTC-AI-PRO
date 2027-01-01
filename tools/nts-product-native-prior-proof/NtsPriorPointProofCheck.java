package expo.modules.btclocalanalysis;

import java.util.Arrays;
import java.util.Collections;

/** Explicit synthetic inputs only. The actual native provider and original
 * runtime must later independently pass with real authenticated receipts. */
public final class NtsPriorPointProofCheck {
    private static final long W=1798790000000L,M=100000L;
    private static final String G="synthetic_generation",N="synthetic_network";
    private static NtsTimeLedger.Point p(long d){return new NtsTimeLedger.Point(W+d,M+d);}
    private static void need(boolean okay,String msg){if(!okay)throw new AssertionError(msg);}
    private static void add(NtsTimeLedger l,int i,long offset,long half){
        long d=20000L*i;NtsTimeLedger.Point q=p(d);
        NtsTimeLedger.Sample s=new NtsTimeLedger.Sample(G,String.format("%064x",i+1),N,q.wall,q.elapsed,q.wall+offset-half,q.wall+offset+half,q.wall,q.elapsed,q.wall);
        need(l.accept(s,p(d+1),N),"synthetic receipt "+i+" "+l.reason());
    }
    private static final class F {
        final NtsTimeLedger ledger=new NtsTimeLedger();
        final NtsFixedSessionStudy fixed;
        final NtsPriorPointProofResearch map;
        F(){
            ledger.begin(G,N);for(int i=0;i<3;i++)add(ledger,i,0,5);
            fixed=NtsFixedSessionStudy.open(ledger,N,G,1,p(42000),p(42001),20);
            need(fixed!=null,"fixed original");
            map=new NtsPriorPointProofResearch(ledger,fixed,1,G,N);
            NtsFixedSessionStudy.Batch b=fixed.verify(1,N,Collections.singletonList(p(42000)),p(42002));
            need(b!=null&&map.seal(b,Collections.singletonList(p(42000)),p(42002)),"seal origin");
            need(map.exactStamp(b,p(42002),W+42000-6,W+42000+6),"original exact pair");
            need(!map.exactStamp(b,p(42002),W+42000-26,W+42000+26),"fixed hull is not exact prior pair");
        }
        NtsFixedSessionStudy.Batch shifted(long offset,long half){
            add(ledger,3,offset,half);
            NtsTimeLedger.Point lo=new NtsTimeLedger.Point(W+60002,M+60001);
            NtsTimeLedger.Point hi=new NtsTimeLedger.Point(W+60002,M+60003);
            NtsFixedSessionStudy.Batch b=fixed.verify(1,N,Arrays.asList(lo,hi),p(60005));
            need(b!=null&&map.seal(b,Arrays.asList(lo,hi),p(60005)),"seal actual candidate coordinates");
            return b;
        }
    }
    public static void main(String[] args){
        F f=new F();
        NtsTimeLedger wrong=new NtsTimeLedger();wrong.begin(G,N);
        boolean refused=false;
        try{new NtsPriorPointProofResearch(wrong,f.fixed,1,G,N);}
        catch(IllegalArgumentException expected){refused=true;}
        need(refused,"different actual ledger object refused even with equal names");
        NtsTimeLedger.Point lo=new NtsTimeLedger.Point(W+60002,M+60001),hi=new NtsTimeLedger.Point(W+60002,M+60003);
        NtsFixedSessionStudy.Batch b=f.shifted(3,3);
        // Latest receipt delivered at earliest elapsed exactly: unavailable
        // there, available at latest. Old projection stays in the union.
        NtsPriorPointProofResearch.Stamp q=f.map.observedRange(b,p(60005),lo,hi);
        need(q!=null&&q.low==W+59993&&q.high==W+60011,"strict earlier anchor union");
        need(f.map.exactStamp(b,p(60005),W+59993,W+60009),"prior exact earliest");
        need(f.map.exactStamp(b,p(60005),W+60002,W+60010),"new prior exact later");
        need(!f.map.exactStamp(b,p(60005),q.low,q.high),"range not silently registered as point");
        System.out.println("SYNTHETIC_EARLIEST "+q.low+" "+q.high);
        // Newer wider prior must also widen the upper result.
        f=new F();b=f.shifted(0,12);q=f.map.observedRange(b,p(60005),lo,hi);
        need(q!=null&&q.low==W+59993&&q.high==W+60016,"later verified wider endpoint retained");
        System.out.println("SYNTHETIC_WIDER "+q.low+" "+q.high);
        // Old receipt may age out of source history but the immutable stamp
        // from actual validated original point was already saved.
        for(int i=4;i<=12;i++)add(f.ledger,i,0,5);
        b=f.fixed.verify(1,N,Collections.singletonList(p(240002)),p(240003));
        need(b!=null&&f.map.seal(b,Collections.singletonList(p(240002)),p(240003)),"fresh actual batch");
        need(f.ledger.exactCertifiedPriorResearch(G,N,p(42000))==null,"old source anchor actually evicted");
        need(f.map.exactStamp(b,p(240003),W+42000-6,W+42000+6),"retained original immutable stamp");
        need(!f.map.exactStamp(b,p(240003),W+42000-7,W+42000+6),"fabricated old pair refused");
        need(f.map.observedRange(b,p(240003),lo,hi)==null,"stale callback not from current batch refused");
        need(!f.map.exactStamp(b,p(240003),W+42000-6,W+42000+6),"map immediately revoked after stale proof");
        // Cannot insert a point not in originally verified native batch.
        f=new F();b=f.fixed.verify(1,N,Collections.singletonList(p(42003)),p(42004));
        need(b!=null&&!f.map.seal(b,Collections.singletonList(p(42002)),p(42004)),"unverified point refused");
        // Native source revoke closes all old stamp access; never reopen.
        f=new F();b=f.shifted(3,3);f.ledger.revoke("synthetic stop");
        need(!f.map.exactStamp(b,p(60005),W+59993,W+60009),"source revoked");
        f.ledger.begin(G,N);need(!f.map.exactStamp(b,p(60006),W+59993,W+60009),"same identifier cannot revive map");
        System.out.println("SYNTHETIC_NATIVE_PRIOR_PASS original fixed retained; no real source, UI, market, or publication");
    }
}
