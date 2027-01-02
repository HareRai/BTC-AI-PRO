import expo.modules.btclocalanalysis.LiveFrameBuffer;
import expo.modules.btclocalanalysis.DecisionSessionGuard;
public final class DecisionSessionGuardCheck {
    private static final long W=1796083237000L,E=100000;
    static void check(boolean v,String label){if(!v)throw new AssertionError(label);}
    public static void main(String[] args){
        LiveFrameBuffer b=new LiveFrameBuffer();
        long id=b.begin(W,E);
        check(b.append(id,W+1,E+1,"old"),"first");
        var chosen=b.snapshot(id,W+100,E+100);
        check(DecisionSessionGuard.current(chosen,b.snapshot(id,W+101,E+101),W+1,W+100),"same immutable frame revision");
        check(!DecisionSessionGuard.current(chosen,b.snapshot(id,W+101,E+101),W+101,W+100),"future quote");
        check(!DecisionSessionGuard.current(chosen,b.snapshot(id,W+101,E+101),W-10000,W+100),"stale quote");
        check(!DecisionSessionGuard.current(chosen,b.snapshot(id,W+2201,E+2201),W+1,W+100),"callback late");
        check(!DecisionSessionGuard.current(chosen,b.snapshot(id,W+101,E+101),W+1,W+99),"decision time wrong");
        check(b.append(id,W+2202,E+2202,"new"),"new frame");
        check(!DecisionSessionGuard.current(chosen,b.snapshot(id,W+2202,E+2202),W+1,W+100),"changed revision");
        b.invalidate(id);
        check(!DecisionSessionGuard.current(chosen,b.snapshot(id,W+2203,E+2203),W+1,W+100),"closed");
        long next=b.begin(W,E);
        check(b.append(next,W+1,E+1,"old"),"replacement frame");
        check(!DecisionSessionGuard.current(chosen,b.snapshot(next,W+101,E+101),W+1,W+100),"new session");
        System.out.println("Native final-handoff guard: 8 cases, 1 current + 7 rejected; no publication.");
    }
}
