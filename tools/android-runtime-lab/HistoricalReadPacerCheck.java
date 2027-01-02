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
    static void windowChecks()throws Exception{
        long[][] phases={{0,2000},{1999,1},{2000,0},{35999,0},{36000,26000},{59999,2001}};
        for(long[] pair:phases)check(HistoricalReadPacer.minuteWindowDelay(BASE+pair[0])==pair[1],"minute phase "+pair[0]);
        Clock c=new Clock();c.elapsed=12000L;long deadline=c.elapsed+95000L;
        var p=new HistoricalReadPacer(c,deadline);var sampler=new ClosedPairPolicy(c,deadline);
        var requests=new java.util.ArrayList<Long>();var minuteEnds=new java.util.ArrayList<Long>();
        ClosedPairPolicy.Reader<Long> reader=(period,end)->{
            p.beforeRead(()->true);
            long requested=c.wall();requests.add(requested);
            if("1m".equals(period))minuteEnds.add(end);
            c.elapsed+=550L;p.afterRead(requested,c.wall(),()->true);return end;
        };
        String[] periods={"1w","1d","4h","1h","30m","15m","5m"};
        long[] steps={604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L};
        for(int i=0;i<periods.length;i++)
            check(sampler.read(periods[i],steps[i],i==0?345600000L:0L,reader,()->true).reason==null,"prior pair "+periods[i]);
        var minute=sampler.readHistoricalMinute(reader,()->true,p);
        check(minute.reason==null&&minute.requests==2&&requests.size()==16,"sixteen exact requests");
        check(minuteEnds.equals(java.util.List.of(BASE+60000L,BASE+60000L)),"new minute chosen after pacing");
        check(requests.get(14)>=BASE+62000L&&requests.get(15)<BASE+120000L,"same safe minute");
        for(int i=1;i<requests.size();i++)check(requests.get(i)-requests.get(i-1)>=3500L,"strict actual gap "+i);
        Clock late=new Clock();late.elapsed=55000L;var lp=new HistoricalReadPacer(late,late.elapsed+20000L);
        var lr=new ClosedPairPolicy(late,late.elapsed+20000L).readHistoricalMinute((period,end)->{throw new AssertionError("deadline read");},()->true,lp);
        check(lr.reason==ClosedPairPolicy.Reason.DEADLINE&&lr.requests==0,"deadline rejects waiting without network");
        Clock cancel=new Clock();cancel.elapsed=55000L;var cp=new HistoricalReadPacer(cancel,150000L);
        var cr=new ClosedPairPolicy(cancel,150000L).readHistoricalMinute((period,end)->{throw new AssertionError("cancelled read");},()->cancel.elapsed<56000L,cp);
        check(cr.reason==ClosedPairPolicy.Reason.CANCELLED&&cr.requests==0,"cancellation during wait");
        Clock fail=new Clock();fail.elapsed=15000L;var fp=new HistoricalReadPacer(fail,110000L);
        var calls=new int[]{0};var fr=new ClosedPairPolicy(fail,110000L).readHistoricalMinute((period,end)->{
            if(++calls[0]==2)throw new ClosedPairPolicy.Failure(ClosedPairPolicy.Reason.NETWORK);
            return end;
        },()->true,fp);
        check(fr.reason==ClosedPairPolicy.Reason.NETWORK&&fr.requests==2&&fr.pages.isEmpty()&&calls[0]==2,"no hidden replacement after network failure");
        Clock rolled=new Clock();rolled.elapsed=35000L;var rp=new HistoricalReadPacer(rolled,130000L);
        var rr=new ClosedPairPolicy(rolled,130000L).readHistoricalMinute((period,end)->{rolled.elapsed+=26000L;return end;},()->true,rp);
        check(rr.reason==ClosedPairPolicy.Reason.BOUNDARY&&rr.requests==1&&rr.pages.isEmpty(),"cross-boundary response rejected");
        Clock limited=new Clock();limited.elapsed=15000L;var qp=new HistoricalReadPacer(limited,110000L);
        var qr=new ClosedPairPolicy(limited,110000L).readHistoricalMinute((period,end)->{throw ClosedPairPolicy.rateLimit("100410",null,null,limited.wall());},()->true,qp);
        check(qr.reason==ClosedPairPolicy.Reason.RATE_LIMIT&&qr.requests==1&&qr.cooldownMs>=300000L,"original rate limit");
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
        windowChecks();
        System.out.println("Historical wall receipt pacing and minute window: "+count+" checks passed (synthetic).");
    }
}
