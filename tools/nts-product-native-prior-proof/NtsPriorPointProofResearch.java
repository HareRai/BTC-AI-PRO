package expo.modules.btclocalanalysis;

import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/** Reject-only research overlay. All inputs must come from the original
 * actual native source and originally verified batch, not JavaScript.
 * No strategy, readiness, market authority, or publication is conferred.
 * Provider must serialize calls on its existing native monitor and must
 * revoke this map before dropping its actual owner/source. */
final class NtsPriorPointProofResearch {
    static final int CAP=200000;
    private final NtsTimeLedger ledger;
    private final NtsFixedSessionStudy fixed;
    private final long session;
    private final String generation,network;
    private final Map<NtsTimeLedger.Point,Stamp> points=new HashMap<>();
    private final Set<Stamp> stamps=new HashSet<>();
    private boolean revoked;
    static final class Stamp {
        final long low,high;
        private Stamp(long lo,long hi){low=lo;high=hi;}
        @Override public boolean equals(Object o){return o instanceof Stamp&&((Stamp)o).low==low&&((Stamp)o).high==high;}
        @Override public int hashCode(){return Objects.hash(low,high);}
    }
    NtsPriorPointProofResearch(NtsTimeLedger l,NtsFixedSessionStudy f,long s,String g,String n){
        ledger=Objects.requireNonNull(l);fixed=Objects.requireNonNull(f);
        if(s<=0L||g==null||n==null||!f.ownsNativePriorResearch(l,g,n,s))throw new IllegalArgumentException("source owner");
        session=s;generation=g;network=n;
    }
    synchronized void revoke(){revoked=true;points.clear();stamps.clear();}
    private boolean deny(){revoke();return false;}
    private boolean current(NtsFixedSessionStudy.Batch b,NtsTimeLedger.Point now){
        return !revoked&&b!=null&&b.session==session&&ledger.generationActive(generation,network)
            &&fixed.ownsNativePriorResearch(ledger,generation,network,session)&&fixed.currentBatch(b,now,network);
    }
    private static boolean inside(NtsTimeLedger.Bounds inner,NtsTimeLedger.Bounds outer){
        return inner!=null&&outer!=null&&inner.valid()&&outer.valid()&&outer.low<=inner.low&&inner.high<=outer.high;
    }
    /** Capture immutable exact point pairs only at the original successful
     * native validation, never regenerate a past pair after ledger eviction.
     * The original fixed batch holds a private exact point membership set. */
    synchronized boolean seal(NtsFixedSessionStudy.Batch batch,List<NtsTimeLedger.Point> actual,NtsTimeLedger.Point now){
        if(!current(batch,now)||actual==null||actual.isEmpty()||actual.size()>8192||!batch.matchesPointsResearch(actual))return deny();
        Map<NtsTimeLedger.Point,Stamp> next=new HashMap<>();
        int newCount=0;
        for(NtsTimeLedger.Point p:actual){
            if(p==null)return deny();
            NtsTimeLedger.Bounds outer=batch.at(p);
            NtsTimeLedger.Bounds prior=ledger.exactCertifiedPriorResearch(generation,network,p);
            if(!inside(prior,outer))return deny();
            Stamp value=new Stamp(prior.low,prior.high);
            Stamp old=points.get(p);
            if(old!=null&&!old.equals(value))return deny();
            Stamp staged=next.put(p,value);
            if(staged!=null&&!staged.equals(value))return deny();
            if(old==null&&staged==null)newCount++;
        }
        if(points.size()+newCount>CAP||(!points.containsKey(batch.origin)&&!next.containsKey(batch.origin)))return deny();
        points.putAll(next);stamps.addAll(next.values());return true;
    }
    /** Does not alone establish any freshness/causality. Original TTL and
     * live owner/ACK checks still apply at every actual SQLite check. */
    synchronized boolean exactStamp(NtsFixedSessionStudy.Batch b,NtsTimeLedger.Point now,long low,long high){
        if(!current(b,now))return deny();
        return stamps.contains(new Stamp(low,high));
    }
    /** Match the original Python PriorPointEnvelope.observed_range, using
     * the same certified anchor available strictly before earliest possible
     * worker instant. Exact independently sealed point pairs may only widen. */
    synchronized Stamp observedRange(NtsFixedSessionStudy.Batch b,NtsTimeLedger.Point now,
                                     NtsTimeLedger.Point lo,NtsTimeLedger.Point hi){
        if(!current(b,now)||lo==null||hi==null||lo.wall!=hi.wall||hi.elapsed<lo.elapsed||
            hi.elapsed-lo.elapsed>20L){deny();return null;}
        Stamp a=points.get(lo),z=points.get(hi);
        NtsTimeLedger.Bounds outer0=b.at(lo),outer1=b.at(hi);
        NtsTimeLedger.Bounds[] same=ledger.sameCertifiedPriorResearch(generation,network,lo,hi);
        if(a==null||z==null||outer0==null||outer1==null||same==null||
            !inside(same[0],outer0)||!inside(same[1],outer1)){deny();return null;}
        long d=hi.elapsed-lo.elapsed;
        long l=Math.min(Math.min(same[0].low,same[1].low-d),a.low);
        long h=Math.max(Math.max(same[0].high+d,same[1].high),z.high);
        if(outer0.low>l||l>a.low||h<z.high||h>outer1.high||l>h){deny();return null;}
        return new Stamp(l,h);
    }
}
