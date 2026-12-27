import expo.modules.btclocalanalysis.ClosedPairPolicy;
import expo.modules.btclocalanalysis.HistoricalReadPacer;

public final class HistoricalReadPacerCheck {
    static final long BASE=1798374960000L;
    static int count;
    static class Clock implements ClosedPairPolicy.Clock {
        long elapsed,offset;
        public long wall(){return BASE+elapsed+offset;}
        public long elapsed(){return elapsed;}
        public void sleep(long n){elapsed+=n;}
    }
    static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);count++;}
    static void denied(HistoricalReadPacer p,ClosedPairPolicy.Reason why,java.util.function.BooleanSupplier active)throws Exception{
        try{p.beforeRead(active);throw new AssertionError("should deny "+why);}
        catch(ClosedPairPolicy.Failure e){check(e.reason==why,"typed "+why);}
    }
    public static void main(String[] args)throws Exception{
        Clock c=new Clock();var h=new HistoricalReadPacer(c,95000);
        h.beforeRead(()->true);c.elapsed=2;long r=c.wall();c.elapsed=1000;h.afterRead(r,c.wall(),()->true);
        c.elapsed=3500;h.beforeRead(()->true);check(c.elapsed==3502,"actual reader request two ms later than scheduler");
        long second=c.wall();c.elapsed=9000;h.afterRead(second,c.wall(),()->true);
        h.beforeRead(()->true);check(c.elapsed==9001,"long response requires distinct next wall timestamp");
        long third=c.wall();c.elapsed=9100;h.afterRead(third,c.wall(),()->true);
        denied(h,ClosedPairPolicy.Reason.CANCELLED,()->false);
        c.offset=501;denied(h,ClosedPairPolicy.Reason.RESPONSE,()->true);
        c.offset=0;c.elapsed=95000;denied(h,ClosedPairPolicy.Reason.DEADLINE,()->true);
        Clock late=new Clock();var p=new HistoricalReadPacer(late,4000);p.beforeRead(()->true);
        late.elapsed=1000;long q=late.wall();late.elapsed=2000;p.afterRead(q,late.wall(),()->true);
        denied(p,ClosedPairPolicy.Reason.DEADLINE,()->true);
        Clock bad=new Clock();var b=new HistoricalReadPacer(bad,95000);
        b.beforeRead(()->true);try{b.afterRead(bad.wall()-1,bad.wall(),()->true);throw new AssertionError("pre-session");}
        catch(ClosedPairPolicy.Failure e){check(e.reason==ClosedPairPolicy.Reason.RESPONSE,"pre-session rejected");}
        System.out.println("Historical wall receipt pacing: "+count+" checks passed (synthetic).");
    }
}
