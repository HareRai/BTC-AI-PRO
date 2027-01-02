package expo.modules.btclocalanalysis;
import java.util.*;
public final class CaptureBracketSessionCheck {
    static final long W=1798446600000L,M=1000000L;
    static final String[] ORDER={"1w","1w","1d","1d","4h","4h","1h","1h","30m","30m","15m","15m","5m","5m","contracts","premiumIndex","fundingRate","1m","1m"};
    static int checks;
    static void check(boolean x,String why){checks++;if(!x)throw new AssertionError(why);}
    static final class Fake implements CaptureBracketSession.Clock,CaptureBracketSession.Reader{
        long t=M,wallDelta=0,offset=950,rtt=100;int calls,cancelAt=-1,quotaAt=-1,throwAt=-1;boolean jump=false;
        public long wall(){return W+t-M+wallDelta;}
        public long elapsed(){return t;}
        public void sleep(long ms){t+=ms;}
        public ClockEvidence.Sample read(long deadline)throws Exception{
            calls++;if(calls==throwAt)throw new IllegalStateException("fixture");
            long start=t,w=wall();t+=rtt;if(jump)wallDelta+=50;
            return new ClockEvidence.Sample(w,wall(),start,t,w+rtt/2+offset);
        }
        boolean active(){return calls!=cancelAt;}
        boolean quota(){return calls!=quotaAt;}
        CaptureClockBracket.Point pt(){return new CaptureClockBracket.Point(wall(),t);}
    }
    static CaptureBracketSession session(Fake f){return new CaptureBracketSession(f,f,f::active,f::quota);}
    static List<RestClockLedger.Entry> rest(CaptureClockBracket.Point start){
        var rows=new ArrayList<RestClockLedger.Entry>();
        for(int i=0;i<19;i++){long d=1000L+3500L*i;
            rows.add(new RestClockLedger.Entry(ORDER[i],start.wall+d,start.wall+d+100,start.mono+d,start.mono+d+100));}return rows;
    }
    static void run(Fake f,boolean complete){
        var s=session(f);
        if(!s.prepare()){check(!complete&&s.state()==CaptureBracketSession.State.FAILED,"prep fail");return;}
        try{if(!s.awaitCaptureStart()){check(!complete,"pre gap failed");return;}}catch(InterruptedException ex){throw new AssertionError(ex);}var start=f.pt();
        if(!s.captureStarted(start)){check(!complete,"start failure");return;}
        if(complete){
            var before=s.provisionalSamples();
            check(before!=null&&before.size()==5,"exact provisional sample group");
            try{before.clear();throw new AssertionError("mutable provisional sample list");}
            catch(UnsupportedOperationException expected){check(true,"immutable pre");}
        }
        f.sleep(70000L);var end=f.pt();
        if(!s.captureEnded(end)){check(!complete,"end failure");return;}
        var r=s.finish(19,rest(start),Arrays.asList(start,end));
        boolean success=r!=null&&r.endBounds!=null;
        check(success==complete,"completion");
        check(s.state()==(complete?CaptureBracketSession.State.COMPLETE:CaptureBracketSession.State.FAILED),"terminal state");
        if(complete){check(f.calls==10,"exact ten requests");
            var receipt=s.takeFullReferenceSamples();check(receipt!=null&&receipt.pre.size()==5&&receipt.post.size()==5,"exact full samples");
            check(s.takeFullReferenceSamples()==null,"full samples one use");
            check(s.finish(19,rest(start),Arrays.asList(start,end))==null&&f.calls==10,"one use");
        }else check(s.takeFullReferenceSamples()==null,"failed session has no full receipt");
    }
    public static void main(String[]args){
        run(new Fake(),true);
        for(int i=0;i<=10;i++){
            var f=new Fake();f.cancelAt=i;run(f,false);check(f.calls<=i,"cancel no further read "+i);
            f=new Fake();f.quotaAt=i;run(f,false);check(f.calls<=i,"quota no further read "+i);
        }
        for(int i=1;i<=10;i++){var f=new Fake();f.throwAt=i;run(f,false);check(f.calls==i,"no retry "+i);}
        var f=new Fake();f.jump=true;run(f,false);check(f.calls==1,"jump stop");
        f=new Fake();f.rtt=301;run(f,false);check(f.calls==5,"long RTT bounded");
        f=new Fake();var s=session(f);check(s.prepare(),"prepare");check(!s.captureStarted(f.pt()),"gap");
        f=new Fake();s=session(f);check(s.prepare(),"prepare");f.sleep(31000);check(!s.captureStarted(f.pt()),"stale pre");
        f=new Fake();s=session(f);check(s.prepare(),"prepare");f.sleep(3500);check(s.captureStarted(f.pt()),"start");f.sleep(95000);check(!s.captureEnded(f.pt()),"market deadline unchanged");
        f=new Fake();s=session(f);check(s.prepare(),"prepare");f.sleep(3500);check(s.captureStarted(f.pt()),"start");f.sleep(70000);check(s.captureEnded(f.pt()),"end");f.sleep(1000);check(s.finish(19,Collections.emptyList(),Collections.emptyList())==null&&f.calls==5,"stale post");
        for(int i=0;i<100;i++){f=new Fake();f.offset=-4000+80L*i;run(f,true);}
        System.out.println("CaptureBracketSession: "+checks+" checks passed (synthetic, no transport)");
    }
}
