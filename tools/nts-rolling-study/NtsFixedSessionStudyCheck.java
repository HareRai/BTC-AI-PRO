package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.Arrays;

public final class NtsFixedSessionStudyCheck {
    static final long W=1798750800000L,M=100000L;static int n;
    static void ck(boolean b,String why){n++;if(!b)throw new AssertionError(why);}
    static NtsTimeLedger.Point p(long d){return new NtsTimeLedger.Point(W+d,M+d);}
    static String uid(int i){return String.format("%064x",i+50);}
    static NtsTimeLedger.Sample r(int i,long shift){
        long d=i*16000L;
        return new NtsTimeLedger.Sample("synthetic",uid(i),"net",W+d,M+d,W+d+shift,W+d+shift+80,
            W+d+140,M+d,W+d);
    }
    static NtsTimeLedger initial(){
        NtsTimeLedger l=new NtsTimeLedger();l.begin("synthetic","net");
        for(int i=0;i<3;i++)ck(l.accept(r(i,100),p(i*16000L+1),"net"),"actual synthetic prior");
        return l;
    }
    public static void main(String[] args){
        NtsTimeLedger l=initial();
        NtsFixedSessionStudy g=NtsFixedSessionStudy.open(l,"net","synthetic",7,p(33000),p(33001),10);
        ck(g!=null,"bounded opening");ck(NtsFixedSessionStudy.open(l,"net","synthetic",7,p(32001),p(33001),10)==null,"same-ms source availability not proven");
        ArrayList<NtsTimeLedger.Point> points=new ArrayList<>(Arrays.asList(p(33000),p(36500)));
        NtsFixedSessionStudy.Batch b=g.verify(7,"net",points,p(36501));
        ck(b!=null&&g.currentBatch(b,p(36502),"net"),"exact batch");ck(b.at(p(36500)).low-b.at(p(33000)).low==3500L,"original pacing lower");
        ck(b.at(p(36500)).high-b.at(p(33000)).high==3500L,"original pacing upper");
        points.add(p(36501));ck(b.at(p(36501))==null,"no unverified point");
        ck(l.accept(r(3,101),p(48001),"net"),"valid renewal");
        ck(g.verify(7,"net",Arrays.asList(p(48002),p(49000)),p(49001))!=null,"contained renewal");
        ck(!g.currentBatch(b,p(49002),"net"),"old evidence not current after new batch");
        // Overlaps old sample but its wider interval escapes fixed origin;
        // never widen/shift fixed view or silently reuse earlier reference.
        ck(l.accept(r(4,130),p(64001),"net"),"consistent shifted synthetic sample");
        ck(g.verify(7,"net",Arrays.asList(p(64002)),p(64003))==null&&g.revoked(),"fixed envelope escape");
        ck(g.verify(7,"net",Arrays.asList(p(64004)),p(64005))==null,"terminal revocation");
        l=initial();g=NtsFixedSessionStudy.open(l,"net","synthetic",7,p(33000),p(33001),10);
        ck(g.verify(8,"net",Arrays.asList(p(35000)),p(35001))==null,"session changed");
        l=initial();g=NtsFixedSessionStudy.open(l,"net","synthetic",7,p(33000),p(33001),10);
        ck(g.verify(7,"other",Arrays.asList(p(35000)),p(35001))==null,"network changed");
        l=initial();g=NtsFixedSessionStudy.open(l,"net","synthetic",7,p(33000),p(33001),10);
        ck(g.verify(7,"net",Arrays.asList(p(80000)),p(80001))==null,"reference expiry");
        l=initial();g=NtsFixedSessionStudy.open(l,"net","synthetic",7,p(33000),p(33001),10);
        b=g.verify(7,"net",Arrays.asList(p(35000)),p(35001));ck(b!=null&&!g.currentBatch(b,p(37001),"net"),"actual 2s handoff exceeded");
        l=initial();g=NtsFixedSessionStudy.open(l,"net","synthetic",7,p(33000),p(33001),10);
        l.begin("other","net");ck(g.verify(7,"net",Arrays.asList(p(35000)),p(35001))==null,"source generation changed");
        System.out.println("NtsFixedSessionStudy checks="+n+" (synthetic only; not runtime)");
    }
}
