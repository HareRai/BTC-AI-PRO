package expo.modules.btclocalanalysis;
public final class NtsAcceptedSliceCheck {
 static final long W=1798790000000L,M=100000L;
 static final String G="synthetic_generation",N="synthetic_network";
 static NtsTimeLedger.Point p(long d){return new NtsTimeLedger.Point(W+d,M+d);}
 static void need(boolean ok,String msg){if(!ok)throw new AssertionError(msg);}
 static void add(NtsTimeLedger l,int i,long offset,long half){
    long d=20000L*i;NtsTimeLedger.Point q=p(d);
    NtsTimeLedger.Sample a=new NtsTimeLedger.Sample(G,String.format("%064x",i+1),N,q.wall,q.elapsed,q.wall+offset-half,q.wall+offset+half,q.wall,q.elapsed,q.wall);
    need(l.accept(a,p(d+1),N),"native original sample "+i);
 }
 public static void main(String[] args){
    NtsTimeLedger l=new NtsTimeLedger();l.begin(G,N);
    for(int i=0;i<3;i++)add(l,i,0,5);
    need(l.current(p(42000),N)!=null,"actual original source current");
    need(l.sealAcceptedSliceResearch(G,N,0,4,p(42000))==null,"future count refused");
    need(l.sealAcceptedSliceResearch(G,N,1,3,p(42000))==null,"short source slice refused");
    need(l.sealAcceptedSliceResearch(G,N,0,3,p(39999))==null,"future delivery refused");
    need(l.current(p(42000),N)!=null,"research refusal does not change original source");
    NtsTimeLedger.AcceptedSliceResearch s=l.sealAcceptedSliceResearch(G,N,0,3,p(42000));
    need(s!=null,"current exact native delivered slice");
    add(l,3,3,3);
    NtsTimeLedger.Point lo=new NtsTimeLedger.Point(W+60002,M+60001),hi=new NtsTimeLedger.Point(W+60002,M+60003);
    NtsTimeLedger.Bounds old=s.point(hi),current=l.exactCertifiedPriorResearch(G,N,hi);
    need(old!=null&&current!=null&&old.low==W+59995&&old.high==W+60011&&current.low==W+60002&&current.high==W+60010,"immutable dispatch prior not narrowed by later sample");
    need(s.sameEarliest(lo,hi)!=null,"earlier same anchor");
    need(l.sealAcceptedSliceResearch(G,N,0,3,p(60005))==null,"cannot mint older accepted count");
    need(l.current(p(60005),N)!=null,"native proof cutoff before seal");
    NtsTimeLedger.AcceptedSliceResearch s2=l.sealAcceptedSliceResearch(G,N,0,4,p(60005));
    need(s2!=null&&s2.point(hi).low==current.low,"next exact complete delivered slice");
    l.revoke("synthetic owner stop");need(s.point(lo)==null&&s2.point(hi)==null,"all detached slice access revoked");
    l.begin(G,N);for(int i=0;i<3;i++)add(l,i,0,5);
    need(s.point(lo)==null&&s2.point(hi)==null,"same generation text cannot revive old object");
    // Original live ledger still applies its own reference age, independent
    // of the immutable slice. No old source becomes current.
    need(l.current(p(84000),N)!=null,"ordinary live source still works");
    System.out.println("SYNTHETIC_ACCEPTED_SLICE_PASS exact original accepted cutoff, later sample isolation, owner epoch revoke; no current authorization");
 }
}
