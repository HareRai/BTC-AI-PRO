package expo.modules.btclocalanalysis;

import java.util.ArrayList;

/** Reproduce the actual 3499ms wall / 3500ms mono Android acquisition. */
public class RollingRequestPacerCheck {
    static final long BASE=1798684200000L;
    static class Clock implements ClosedPairPolicy.Clock{
        long elapsed=200000L,wall=BASE;
        public long wall(){return wall;}
        public long elapsed(){return elapsed;}
        public void sleep(long n){wall+=n;elapsed+=n;}
    }
    static void check(boolean condition,String label){if(!condition)throw new AssertionError(label);}
    interface Task {void run()throws Exception;}
    static void deny(ClosedPairPolicy.Reason reason,Task task)throws Exception{
        try{task.run();throw new AssertionError("expected "+reason);}catch(ClosedPairPolicy.Failure f){check(f.reason==reason,"expected "+reason+" got "+f.reason);}
    }
    public static void main(String[] args)throws Exception{
        Clock c=new Clock();
        long deadline=c.elapsed+95000;
        RollingRequestPacer pacer=new RollingRequestPacer(c);
        ArrayList<RollingRequestPacer.Stamp> stamps=new ArrayList<>();
        // Exact raw clock deltas of the failed device, starting with 1w.
        long[] gaps={3500,3500,3500,3500,3500,3500,3501,3500,3500,3500,3500,3500,3500,3500,3501,3499,3500,3500,3501};
        // Actual ordinal 17 (premiumIndex) is 3499ms from contracts.
        for(int i=0;i<19;i++){
            if(i>0){
                var prev=stamps.get(i-1);
                c.wall=prev.wall()+gaps[i-1];
                c.elapsed=prev.elapsed()+((i==16)?3500:gaps[i-1]);
            }
            var call=pacer.call(deadline,()->true);
            var stamp=call.begin();
            if(i>0){
                var prev=stamps.get(i-1);
                check(stamp.wall()-prev.wall()>=3500,"actual wall gap "+i);
                check(stamp.elapsed()-prev.elapsed()>=3500,"actual monotonic gap "+i);
                if(i==16)check(stamp.wall()-prev.wall()==3500&&stamp.elapsed()-prev.elapsed()==3501,"correct 1ms wait");
            }
            stamps.add(stamp);
            c.sleep(250);call.received(stamp,c.wall,c.elapsed);
        }
        check(c.elapsed<deadline,"original 95-second budget");
        var refresh=pacer.call(c.elapsed+95000,()->true);
        var refreshStamp=refresh.begin();
        var last=stamps.get(18);
        check(refreshStamp.wall()-last.wall()>=3500&&refreshStamp.elapsed()-last.elapsed()>=3500,"same pacer through refresh");
        c.sleep(200);refresh.received(refreshStamp,c.wall,c.elapsed);
        deny(ClosedPairPolicy.Reason.RESPONSE,()->refresh.received(refreshStamp,c.wall,c.elapsed));
        deny(ClosedPairPolicy.Reason.DEADLINE,()->pacer.call(c.elapsed+1000,()->true).begin());
        deny(ClosedPairPolicy.Reason.CANCELLED,()->pacer.call(c.elapsed+95000,()->false).begin());
        c.wall+=510;
        deny(ClosedPairPolicy.Reason.RESPONSE,()->pacer.call(c.elapsed+95000,()->true).begin());
        Clock x=new Clock();RollingRequestPacer px=new RollingRequestPacer(x);
        var call=px.call(x.elapsed+95000,()->true);var stamp=call.begin();x.sleep(10001);
        deny(ClosedPairPolicy.Reason.RESPONSE,()->call.received(stamp,x.wall,x.elapsed));
        System.out.println("Rolling actual REST clock pacing: 19 reads + refresh, 3499/3500 correction, duplicate, original deadline, cancel, drift and response bound passed.");
    }
}
