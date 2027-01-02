package expo.modules.btclocalanalysis;
import java.util.*;
public final class CaptureClockBracketCheck {
    static final long W=1798446600000L,M=1000000L;
    static final String[] ORDER={"1w","1w","1d","1d","4h","4h","1h","1h","30m","30m","15m","15m","5m","5m","contracts","premiumIndex","fundingRate","1m","1m"};
    static int checks;
    static void check(boolean condition,String label){checks++;if(!condition)throw new AssertionError(label);}
    static CaptureClockBracket.Point p(long d){return new CaptureClockBracket.Point(W+d,M+d);}
    static ClockEvidence.Sample sample(long d,long offset,long rtt){
        return new ClockEvidence.Sample(W+d,W+d+rtt,M+d,M+d+rtt,W+d+rtt/2+offset);
    }
    static List<ClockEvidence.Sample> group(boolean pre,long offset,long rtt){
        ArrayList<ClockEvidence.Sample> a=new ArrayList<>();
        long start=pre?-21000L:75000L;
        for(int i=0;i<5;i++)a.add(sample(start+i*4000L,offset,rtt));
        return a;
    }
    static List<RestClockLedger.Entry> rest(){
        ArrayList<RestClockLedger.Entry> a=new ArrayList<>();
        for(int i=0;i<19;i++){long d=1000L+3500L*i;a.add(new RestClockLedger.Entry(ORDER[i],W+d,W+d+100,M+d,M+d+100));}
        return a;
    }
    static List<CaptureClockBracket.Point> frames(){return Arrays.asList(p(0L),p(2000L),p(60000L),p(70000L));}
    static CaptureClockBracket.Result audit(List<ClockEvidence.Sample>a,List<ClockEvidence.Sample>b,List<RestClockLedger.Entry>r,List<CaptureClockBracket.Point>f){
        return CaptureClockBracket.audit(p(0),p(70000),a,b,19,r,f);
    }
    static void bad(List<ClockEvidence.Sample>a,List<ClockEvidence.Sample>b,List<RestClockLedger.Entry>r,List<CaptureClockBracket.Point>f,String label){
        check(audit(a,b,r,f).endBounds==null,label);
    }
    public static void main(String[]args){
        var a=group(true,950,100);var b=group(false,950,100);var r=rest();var f=frames();
        var v=audit(a,b,r,f);check(v.endBounds!=null,"valid");
        var q=v.at(p(70000));check(q.past(W+70000+777),"phone slow");check(!q.past(q.lo+1),"ambiguous");check(!q.past(q.hi+1),"future");
        check(q.fresh(q.hi-10000,10000),"ttl edge");check(!q.fresh(q.hi-10001,10000),"stale");
        check(q.scheduled(q.hi+1)&&!q.scheduled(q.hi),"funding strict");
        check(v.at(p(-1))==null&&v.at(p(70001))==null,"out of capture");
        check(v.at(new CaptureClockBracket.Point(W+1000+11,M+1000))==null,"point wall jump");
        check(!new CaptureClockBracket.Bounds(W-1,W+1).boundary(60000,0,W),"minute ambiguity");
        check(new CaptureClockBracket.Bounds(W+10,W+100).boundary(60000,0,W),"minute boundary");
        bad(null,b,r,f,"missing pre");bad(a,null,r,f,"missing post");bad(a,a,r,f,"reused pre");
        bad(group(true,-950,100),b,r,f,"contradictory");bad(a,group(false,950,301),r,f,"all long post");
        bad(group(true,950,301),b,r,f,"all long pre");bad(a,b,r,Collections.emptyList(),"no frames");
        bad(a,b,r,Arrays.asList(p(0),p(5000),p(4999)),"frame reversal");
        bad(a,b,r,Arrays.asList(p(0),new CaptureClockBracket.Point(W+1000+15,M+1000)),"frame jump");
        bad(a,b,r,Arrays.asList(p(70001)),"frame after capture");
        bad(a,b,Collections.emptyList(),f,"no rest");
        for(int i=0;i<19;i++){
            var copy=new ArrayList<>(r);copy.remove(i);bad(a,b,copy,f,"missing "+i);
            copy=new ArrayList<>(r);var e=copy.get(i);
            copy.set(i,new RestClockLedger.Entry(e.label,e.requested,e.received,null,e.receivedElapsed));bad(a,b,copy,f,"missing monotonic "+i);
            copy=new ArrayList<>(r);copy.set(i,new RestClockLedger.Entry(e.label,e.requested,e.received,(Long)e.requestedElapsed+11,e.receivedElapsed));bad(a,b,copy,f,"mutated "+i);
        }
        for(int i=0;i<5;i++){
            var x=new ArrayList<>(a);x.set(i,sample(-40000,950,100));bad(x,b,r,f,"old pre "+i);
            var y=new ArrayList<>(b);y.set(i,sample(101000,950,100));bad(a,y,r,f,"late post "+i);
        }
        // Offset symmetry, randomized per-session bounds and timeliness.
        Random random=new Random(20261228L);
        for(int i=0;i<1500;i++){
            int offset=random.nextInt(8001)-4000,rtt=random.nextInt(100)+20;
            var z=audit(group(true,offset,rtt),group(false,offset,rtt),r,f);
            check(z.endBounds!=null,"valid offset "+i);
            long eventTrue=W+70000+offset;
            check(z.endBounds.lo<=eventTrue&&eventTrue<=z.endBounds.hi,"true time bounded "+i);
            var t=z.at(p(40000));long at=W+40000+offset;
            check(t.lo<=at&&at<=t.hi,"propagation "+i);
            check(!t.past(at+500),"no future "+i);
            check(!t.fresh(at-11000,10000),"no stale "+i);
        }
        System.out.println("CaptureClockBracket: "+checks+" checks passed (synthetic, diagnostic only)");
    }
}
