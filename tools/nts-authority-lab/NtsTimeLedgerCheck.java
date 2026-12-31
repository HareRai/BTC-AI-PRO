package expo.modules.btclocalanalysis;
import java.util.ArrayList;

public final class NtsTimeLedgerCheck {
    static final long W=1798744500000L,M=100000L;static int checks;
    static void check(boolean b,String why){checks++;if(!b)throw new AssertionError(why);}
    static NtsTimeLedger.Point point(long d){return new NtsTimeLedger.Point(W+d,M+d);}
    static String uid(int i){return String.format("%064x",i+1);}
    static NtsTimeLedger.Sample sample(int i){long d=i*16000L;return new NtsTimeLedger.Sample("g",uid(i),"net",W+d,M+d,W+d+800,W+d+890,W+d+845,M+d,W+d);}
    static NtsTimeLedger newLedger(){NtsTimeLedger l=new NtsTimeLedger();l.begin("g","net");return l;}
    static boolean accept(NtsTimeLedger l,NtsTimeLedger.Sample s){return l.accept(s,s.point,s.network);}
    static NtsTimeLedger ready(){NtsTimeLedger l=newLedger();for(int i=0;i<3;i++)check(accept(l,sample(i)),"sample");return l;}
    public static void main(String[] args){
        var l=newLedger();check(l.current(point(0),"net")==null,"no reference");check(accept(l,sample(0)),"first");check(l.current(point(0),"net")==null,"one not certified");check(accept(l,sample(1)),"second");check(l.current(point(16000),"net")==null,"two not certified");check(accept(l,sample(2)),"third");var b=l.current(point(32000),"net");check(b!=null&&b.low==W+32800&&b.high==W+32890,"own bound");check(b.eventFresh(b.low,b.high-b.low),"edge accepted");check(!b.eventFresh(b.low+1,10000),"future by one");check(!b.eventFresh(b.low-1,b.high-b.low),"stale by one");
        check(l.current(point(47000),"net")!=null,"certified latest, no stale narrowing");check(accept(l,sample(3)),"renewal");check(l.current(point(48000),"net")!=null,"renewed");
        l=ready();check(l.current(point(77001),"net")==null,"expires");check(!accept(l,sample(5)),"expired generation refused");
        l=ready();check(l.current(point(32000),"different")==null,"network loss revokes");
        l=ready();check(l.current(new NtsTimeLedger.Point(W+32011,M+32000),"net")==null,"wall jump");
        l=ready();check(!accept(l,sample(2)),"duplicate uid");
        l=ready();check(!accept(l,new NtsTimeLedger.Sample("g",uid(3),"net",W+48000,M+48000,W+49000,W+49100,W+48450,M+48000,W+48000)),"contradiction");
        l=ready();check(!accept(l,new NtsTimeLedger.Sample("g",uid(3),"net",W+48000,M+48000,W+48800,W+48890,W+48000,M+48000,W+48000)),"OS disagreement");
        l=ready();for(int i=3;i<=8;i++)check(accept(l,sample(i)),"capture renewals");ArrayList<NtsTimeLedger.Point> pts=new ArrayList<>();for(int i=0;i<95;i++)pts.add(point(32001+i*1000));var h=l.capture(pts,point(128000),"net");check(h!=null,"capture hull");var a=h.at(pts.get(0));var z=h.at(pts.get(94));check(z.low-a.low==94000&&z.high-a.high==94000,"constant domain");check(h.at(point(100))==null,"unvalidated point");check(h.at(point(32001))!=null,"value coordinate equality");check(!a.eventFresh(a.low+1,10000),"hull future");
        l=ready();pts=new ArrayList<>();pts.add(point(31999));check(l.capture(pts,point(32000),"net")==null,"no future reference");
        l=ready();check(!l.accept(sample(3),point(50001),"net"),"late callback refused");
        l=newLedger();check(accept(l,sample(0)),"warming");check(l.current(point(100),"other")==null,"warming network revoke");check(!accept(l,sample(1)),"warming generation discarded");
        l=newLedger();check(accept(l,sample(0)), "delayed fixture first");check(accept(l,sample(1)), "delayed fixture second");
        check(l.accept(sample(2),point(32010),"net"),"delivered third");pts=new ArrayList<>();pts.add(point(32005));
        check(l.capture(pts,point(32010),"net")==null,"never certify frame before actual Java receipt delivery");
        l=newLedger();check(accept(l,sample(0)), "same-ms first");check(accept(l,sample(1)), "same-ms second");check(l.accept(sample(2),point(32010),"net"),"same-ms third");pts=new ArrayList<>();pts.add(point(32010));check(l.capture(pts,point(32011),"net")==null,"same-ms external order ambiguous");
        l=ready();check(l.accept(sample(3),point(48010),"net"),"delayed fourth");
        pts=new ArrayList<>();pts.add(point(48005));h=l.capture(pts,point(48010),"net");
        check(h!=null&&h.bounds.low==sample(2).at(pts.get(0)).low&&h.bounds.high==sample(2).at(pts.get(0)).high,"prior certified delivery not retroactive renewal");
        l=ready();check(l.accept(new NtsTimeLedger.Sample("g",uid(3),"net",W+48000,M+48000,W+48800,W+48890,
            W+48850,M+48001,W+48001,M+48013,W+48013),point(48014),"net"),"synthetic 12ms full bracket agrees at both endpoints");
        l=ready();check(!l.accept(new NtsTimeLedger.Sample("g",uid(3),"net",W+48000,M+48000,W+48800,W+48890,
            W+48550,M+48000,W+48000,M+48012,W+48012),point(48014),"net"),"start-only OS comparator would accept; full bracket refuses");
        l=ready();check(!l.accept(new NtsTimeLedger.Sample("g",uid(3),"net",W+48000,M+48000,W+48800,W+48890,
            W+48850,M+48000,W+48000,M+48021,W+48021),point(48022),"net"),"21ms read rejected");
        l=ready();check(!l.accept(new NtsTimeLedger.Sample("g",uid(3),"net",W+48000,M+48000,W+48800,W+48890,
            W+48850,M+48000,W+48000,M+48012,W+48018),point(48019),"net"),"raw 6ms continuity mismatch rejected");
        l=ready();l.revoke("owner stop");check(l.current(point(32000),"net")==null,"explicit revocation");
        System.out.println("NtsTimeLedger checks="+checks+" (synthetic; no market or runtime activation)");
    }
}
