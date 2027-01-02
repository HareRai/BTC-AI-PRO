package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Conservative local reference ledger. No system clock change, market
 * parser, strategy decision or publication. Receipts must originate in the
 * authenticated native acquisition adapter; never accept them from JS/market.
 * A group corroborates each activation/renewal, but only the newest sample's
 * own wider interval is projected (no stale narrowing). Fail closed on any
 * invalid evidence or lifecycle revocation. All times are milliseconds in the
 * Android elapsedRealtime/UTC-wall domains, not modified wall timestamps. */
final class NtsTimeLedger {
    static final long MAX_AGE=45000L, MAX_WIDTH=300L, MIN_GAP=16000L,
        MAX_CAPTURE=95000L, RAW_CONTINUITY=10L, OS_AGREEMENT=250L, OS_READ_BRACKET=20L;
    private static final long MIN_EPOCH=1500000000000L,MAX_EPOCH=9999999999999L;
    private static boolean epoch(long t){return t>=MIN_EPOCH&&t<=MAX_EPOCH;}
    private static boolean elapsed(long t){return t>=0L&&t<Long.MAX_VALUE-200000L;}
    private static long drift(long d){return (d*100L+999999L)/1000000L;}
    static final class Point {
        final long wall,elapsed;
        Point(long wall,long elapsed){this.wall=wall;this.elapsed=elapsed;}
        @Override public boolean equals(Object other){return other instanceof Point&&((Point)other).wall==wall&&((Point)other).elapsed==elapsed;}
        @Override public int hashCode(){return 31*Long.hashCode(wall)+Long.hashCode(elapsed);}
    }
    static final class Bounds {
        final long low,high;
        Bounds(long low,long high){this.low=low;this.high=high;}
        boolean valid(){return epoch(low)&&epoch(high)&&low<=high&&high-low<=MAX_WIDTH;}
        boolean eventFresh(long event,long maxAge){return valid()&&epoch(event)&&maxAge>=0L&&event<=low&&high-event<=maxAge;}
        boolean sameBoundary(long step,long offset){return step>0L&&offset>=0L&&offset<=step&&Math.floorDiv(low-offset,step)==Math.floorDiv(high-offset,step);}
    }
    /** Internal detached authenticated receipt produced by the local adapter.
     * Source authentication is checked in native code; this class verifies
     * receipt lineage, uncertainty, clock continuity and corroboration only. */
    static final class Sample {
        final String generation,uid,network;
        final Point point;
        final Bounds bounds;
        final long osTime,osElapsed,osWall,osEndElapsed,osEndWall;
        Sample(String generation,String uid,String network,long wall,long elapsed,long low,long high,
               long osTime,long osElapsed,long osWall){
            this(generation,uid,network,wall,elapsed,low,high,osTime,osElapsed,osWall,osElapsed,osWall);
        }
        Sample(String generation,String uid,String network,long wall,long elapsed,long low,long high,
               long osTime,long osElapsed,long osWall,long osEndElapsed,long osEndWall){
            this.generation=generation;this.uid=uid;this.network=network;this.point=new Point(wall,elapsed);
            this.bounds=new Bounds(low,high);this.osTime=osTime;this.osElapsed=osElapsed;this.osWall=osWall;this.osEndElapsed=osEndElapsed;this.osEndWall=osEndWall;
        }
        Bounds at(Point p){
            if(p==null||!epoch(p.wall)||!elapsed(p.elapsed))return null;
            long d=p.elapsed-point.elapsed;
            if(d<0L||d>MAX_AGE||Math.abs((p.wall-point.wall)-d)>RAW_CONTINUITY)return null;
            long pad=drift(d);Bounds b=new Bounds(bounds.low+d-pad,bounds.high+d+pad);
            return b.valid()?b:null;
        }
    }
    static final class Hull {
        final Point origin;
        final Bounds bounds;
        private final Set<Point> points;
        Hull(Point origin,Bounds bounds,List<Point> points){this.origin=origin;this.bounds=bounds;this.points=new HashSet<>(points);}
        Bounds at(Point p){
            if(!points.contains(p))return null;
            long d=p.elapsed-origin.elapsed;return new Bounds(bounds.low+d,bounds.high+d);
        }
    }
    private String generation,network;
    private boolean revoked=true;
    private String failure="no reference";
    private final Set<String> receipts=new HashSet<>();
    private final ArrayList<Sample> all=new ArrayList<>();
    private static final class Activation {
        final Sample sample;final Point delivered;
        Activation(Sample sample,Point delivered){this.sample=sample;this.delivered=delivered;}
    }
    private final ArrayList<Activation> certified=new ArrayList<>();
    // Separate research-only history of already ACCEPTED native sample
    // objects. Does not extend original live reference age/history or add
    // a new source. If exhausted, disable research only.
    private final ArrayList<Activation> acceptedSliceResearch=new ArrayList<>();
    private Object sliceEpochResearch;
    private boolean sliceDisabledResearch;
    private Sample latest;
    private Point lastObserved;
    synchronized void begin(String generation,String network){
        revoke("new reference generation");
        if(generation==null||generation.isEmpty()||generation.length()>64||network==null||network.isEmpty()||network.length()>128)return;
        this.generation=generation;this.network=network;this.revoked=false;failure="warming reference";
        sliceEpochResearch=new Object();sliceDisabledResearch=false;
    }
    synchronized void revoke(String reason){revoked=true;failure=reason;receipts.clear();all.clear();certified.clear();acceptedSliceResearch.clear();sliceEpochResearch=null;sliceDisabledResearch=true;latest=null;lastObserved=null;generation=null;network=null;}
    synchronized String reason(){return failure;}
    synchronized boolean generationActive(String g,String n){return !revoked&&generation.equals(g)&&network.equals(n);}
    private boolean deny(String reason){revoke(reason);return false;}
    private static boolean hash(String s){if(s==null||s.length()!=64)return false;for(int i=0;i<s.length();i++){char c=s.charAt(i);if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;}return true;}
    synchronized boolean accept(Sample s,Point observed,String activeNetwork){
        if(revoked)return false;
        if(s==null||observed==null||!this.network.equals(activeNetwork)||!generation.equals(s.generation)||!network.equals(s.network)||!hash(s.uid)||!receipts.add(s.uid))return deny("reference identity or duplicate");
        if(receipts.size()>1024)return deny("reference session evidence cap");
        long w=s.point.wall,m=s.point.elapsed;
        if(!epoch(w)||!elapsed(m)||!epoch(observed.wall)||!elapsed(observed.elapsed)||observed.elapsed<m||observed.elapsed-m>2000L||Math.abs((observed.wall-w)-(observed.elapsed-m))>RAW_CONTINUITY||!s.bounds.valid()||s.bounds.low<w-5000L||s.bounds.high>w+5000L)return deny("reference interval or clock range");
        if(!epoch(s.osWall)||!epoch(s.osTime)||!epoch(s.osEndWall)||!elapsed(s.osElapsed)||!elapsed(s.osEndElapsed)||
            s.osElapsed<m||s.osEndElapsed<s.osElapsed||s.osEndElapsed-s.osElapsed>OS_READ_BRACKET||
            s.osEndElapsed>observed.elapsed||s.osEndWall<s.osWall||s.osEndWall>observed.wall||
            Math.abs((s.osEndWall-s.osWall)-(s.osEndElapsed-s.osElapsed))>5L||
            Math.abs((s.osWall-w)-(s.osElapsed-m))>RAW_CONTINUITY||Math.abs((s.osEndWall-w)-(s.osEndElapsed-m))>RAW_CONTINUITY)return deny("independent OS time unavailable or unbounded read");
        // Original 20ms comparator read bracket restored; the existing 5ms
        // raw-coordinate continuity and +/-250ms comparator are unchanged.
        // Require agreement at BOTH bracket endpoints (intersection of
        // acceptable comparisons), not a permissive union. The comparator
        // cannot narrow or grant the authenticated interval.
        long d0=s.osElapsed-m,d1=s.osEndElapsed-m,p0=drift(d0),p1=drift(d1);
        if(s.osTime<Math.max(s.bounds.low+d0-p0,s.bounds.low+d1-p1)-OS_AGREEMENT||
            s.osTime>Math.min(s.bounds.high+d0+p0,s.bounds.high+d1+p1)+OS_AGREEMENT)return deny("independent OS time disagreement");
        if(latest!=null){
            long d=m-latest.point.elapsed;
            if(d<MIN_GAP||d>MAX_AGE||w<latest.point.wall||Math.abs((w-latest.point.wall)-d)>RAW_CONTINUITY)return deny("reference cadence or clock discontinuity");
            Bounds old=latest.at(s.point);
            if(old==null||Math.max(old.low,s.bounds.low)>Math.min(old.high,s.bounds.high))return deny("reference renewal contradiction");
            if(Math.abs((s.osTime-latest.osTime)-(s.osElapsed-latest.osElapsed))>20L)return deny("independent OS clock changed");
        }
        if(lastObserved!=null&&(observed.elapsed<lastObserved.elapsed||observed.wall<lastObserved.wall||Math.abs((observed.wall-lastObserved.wall)-(observed.elapsed-lastObserved.elapsed))>RAW_CONTINUITY))return deny("reference delivery clock discontinuity");
        lastObserved=observed;latest=s;all.add(s);
        long lo=s.bounds.low,hi=s.bounds.high;int fresh=0;
        for(Sample q:all){if(m-q.point.elapsed>MAX_AGE)continue;Bounds b=q.at(s.point);if(b==null)return deny("fresh reference projection failed");lo=Math.max(lo,b.low);hi=Math.min(hi,b.high);fresh++;}
        if(lo>hi)return deny("contemporary reference conflict");
        if(fresh>=3){certified.add(new Activation(s,observed));failure="conditional reference available";}
        else if(!certified.isEmpty())return deny("renewal lost corroboration");
        // A 95s raw capture plus 45s prior evidence fits the retention span.
        all.removeIf(q->m-q.point.elapsed>180000L);certified.removeIf(q->m-q.sample.point.elapsed>180000L);
        if(!sliceDisabledResearch){
            if(acceptedSliceResearch.size()>=365){acceptedSliceResearch.clear();sliceDisabledResearch=true;}
            else acceptedSliceResearch.add(new Activation(s,observed));
        }
        return true;
    }
    private Bounds prior(Point p,boolean external){
        if(p==null||!epoch(p.wall)||!elapsed(p.elapsed))return null;
        for(int i=certified.size()-1;i>=0;i--){Activation a=certified.get(i);if((external?a.delivered.elapsed<p.elapsed:a.delivered.elapsed<=p.elapsed)&&a.delivered.wall<=p.wall)return a.sample.at(p);}
        return null;
    }
    // Research only: caller must already possess a CURRENT verified fixed
    // batch whose exact native points are checked separately. These methods
    // never accept or manufacture receipts or grant readiness.
    synchronized Bounds exactCertifiedPriorResearch(String g,String n,Point p){
        if(!generationActive(g,n)||p==null||!epoch(p.wall)||!elapsed(p.elapsed))return null;
        // Fresh-owner research only: latest and the immediately previous independently
        // corroborated strict-prior anchor. No changes to original current/fixed
        // verification, original expiry or same-earliest callback hypothesis.
        Bounds selected=null;
        for(int i=certified.size()-1;i>=0;i--){
            Activation a=certified.get(i);
            if(a.delivered.elapsed>=p.elapsed||a.delivered.wall>p.wall)continue;
            Bounds b=a.sample.at(p);
            if(selected==null){if(b==null)return null;selected=b;continue;}
            if(b==null)return selected;
            Bounds h=new Bounds(Math.min(selected.low,b.low),Math.max(selected.high,b.high));
            return h.valid()?h:null;
        }
        return selected;
    }
    synchronized Bounds[] sameCertifiedPriorResearch(String g,String n,Point lo,Point hi){
        if(!generationActive(g,n)||lo==null||hi==null||!epoch(lo.wall)||!epoch(hi.wall)
           ||!elapsed(lo.elapsed)||!elapsed(hi.elapsed)||lo.wall!=hi.wall||
           hi.elapsed<lo.elapsed||hi.elapsed-lo.elapsed>20L)return null;
        for(int i=certified.size()-1;i>=0;i--){
            Activation a=certified.get(i);
            // Strict prior delivery at the EARLIEST hypothesis; never select
            // a new sample just because it was delivered before the later one.
            if(a.delivered.elapsed<lo.elapsed&&a.delivered.wall<=lo.wall){
                Bounds b0=a.sample.at(lo),b1=a.sample.at(hi);
                return b0==null||b1==null?null:new Bounds[]{b0,b1};
            }
        }
        return null;
    }
    /** Internal sealed prior evidence. Owner and its native epoch object
     * must remain live; replay is private and cannot certify current time.
     * Generated only by the owner ledger from exact already accepted rows.
     * Never call with JS-supplied sample, clock or market data. */
    final class AcceptedSliceResearch {
        private final Object epochIdentity;
        private final NtsTimeLedger detached;
        final int first,count;
        final Point captured;
        private AcceptedSliceResearch(Object identity,NtsTimeLedger replay,int first,int count,Point captured){
            epochIdentity=identity;detached=replay;this.first=first;this.count=count;this.captured=captured;
        }
        private boolean validOwner(){return !revoked&&!sliceDisabledResearch&&sliceEpochResearch==epochIdentity;}
        Bounds point(Point p){
            synchronized(NtsTimeLedger.this){
                return validOwner()?detached.exactCertifiedPriorResearch(generation,network,p):null;
            }
        }
        Bounds[] sameEarliest(Point lo,Point hi){
            synchronized(NtsTimeLedger.this){
                return validOwner()?detached.sameCertifiedPriorResearch(generation,network,lo,hi):null;
            }
        }
    }
    synchronized AcceptedSliceResearch sealAcceptedSliceResearch(String g,String n,int first,int count,Point captured){
        if(!generationActive(g,n)||sliceDisabledResearch||sliceEpochResearch==null||
            first<0||count>365||count!=acceptedSliceResearch.size()||count-first<3||count-first>12||captured==null||!captured.equals(lastObserved))return null;
        // The actual native caller must separately validate the ORIGINAL fixed
        // proof at captured; this read-only snapshot does not move original now.
        NtsTimeLedger replay=new NtsTimeLedger();replay.begin(g,n);
        for(int i=first;i<count;i++){
            Activation a=acceptedSliceResearch.get(i);
            if(a.delivered.elapsed>captured.elapsed||a.delivered.wall>captured.wall||!replay.accept(a.sample,a.delivered,n))return null;
        }
        if(replay.current(captured,n)==null)return null;
        return new AcceptedSliceResearch(sliceEpochResearch,replay,first,count,captured);
    }
    synchronized Bounds current(Point p,String network){
        if(revoked)return null;
        if(!this.network.equals(network)||p==null||!epoch(p.wall)||!elapsed(p.elapsed)||lastObserved!=null&&(p.elapsed<lastObserved.elapsed||p.wall<lastObserved.wall||Math.abs((p.wall-lastObserved.wall)-(p.elapsed-lastObserved.elapsed))>RAW_CONTINUITY)){deny("network or raw clock changed");return null;}
        lastObserved=p;if(certified.isEmpty())return null;
        if(latest==null||p.elapsed<latest.point.elapsed){deny("raw clock changed");return null;}
        Bounds b=prior(p,false);if(b==null){deny("reference expired or discontinuous");return null;}return b;
    }
    /** Exact external point from an existing native reader, not supplied by
     * JS. The sampler recorded it just before/after its original I/O call.
     * Never use later receipt delivery to certify the point. */
    synchronized Bounds external(Point p,Point now,String network){
        if(current(now,network)==null||p==null||!epoch(p.wall)||!elapsed(p.elapsed)||
            p.elapsed>now.elapsed||now.elapsed-p.elapsed>2000L||p.wall>now.wall||
            Math.abs((now.wall-p.wall)-(now.elapsed-p.elapsed))>RAW_CONTINUITY)return null;
        return prior(p,true);
    }
    /** Broad union enclosing each raw point's own prior reference. No later
     * receipt can retroactively narrow a prior event. No strategy is produced. */
    synchronized Hull capture(List<Point> points,Point now,String network){
        if(current(now,network)==null||points==null||points.isEmpty()||points.size()>8192)return null;
        Point start=points.get(0),last=null;long lo=Long.MAX_VALUE,hi=Long.MIN_VALUE;
        for(Point p:points){
            if(p==null||start==null||!epoch(start.wall)||!elapsed(start.elapsed)||!epoch(p.wall)||!elapsed(p.elapsed)||p.elapsed<start.elapsed||p.elapsed-start.elapsed>=MAX_CAPTURE||p.elapsed>now.elapsed||
               Math.abs((p.wall-start.wall)-(p.elapsed-start.elapsed))>RAW_CONTINUITY||
               last!=null&&(p.elapsed<last.elapsed||p.wall<last.wall)){deny("raw capture discontinuity");return null;}
            Bounds b=prior(p,true);if(b==null){deny("missing prior capture anchor");return null;}
            long d=p.elapsed-start.elapsed;lo=Math.min(lo,b.low-d);hi=Math.max(hi,b.high-d);last=p;
        }
        Bounds b=new Bounds(lo,hi);if(!b.valid()){deny("capture hull too wide");return null;}
        return new Hull(start,b,points);
    }
}
