package expo.modules.btclocalanalysis;
import java.util.*;
public final class RejectedPrefixClockCheck {
    static final long EVENT=1798446600000L,RECEIPT=EVENT-557L,M=1000000L,W=RECEIPT-2000L;
    static int checks;
    static void check(boolean ok,String label){checks++;if(!ok)throw new AssertionError(label);}
    static CaptureClockBracket.Point p(long d){return new CaptureClockBracket.Point(W+d,M+d);}
    static List<CaptureClockBracket.Point> frames(){
        var l=new ArrayList<CaptureClockBracket.Point>();for(int i=0;i<42;i++)l.add(p(i*40L));l.add(p(2000L));return l;
    }
    static List<ClockEvidence.Sample> group(boolean pre,long off,long rtt){
        var l=new ArrayList<ClockEvidence.Sample>();for(int i=0;i<5;i++){
            long d=(pre?-21000:9000)+4000*i;l.add(new ClockEvidence.Sample(W+d,W+d+rtt,M+d,M+d+rtt,W+d+rtt/2+off));
        }return l;
    }
    static String reason(int i,long event,long wall,long ahead){
        return "第 "+i+" 条WebSocket消息核验失败 · K线时间不在周期边界或晚于接收时间 · 1m 开盘"+event+" 接收"+wall+" 周期偏0ms 超前"+ahead+"ms";
    }
    static CaptureClockBracket.RejectedPrefix proof(long offset,int reads){
        return CaptureClockBracket.auditRejectedPrefix(p(0),p(5000),group(true,offset,100),group(false,offset,100),frames(),reads);
    }
    static void sessionChecks(){
        for(int cancel=-1;cancel<=10;cancel++){
            var f=new CaptureBracketSessionCheck.Fake();f.cancelAt=cancel;
            var s=CaptureBracketSessionCheck.session(f);
            if(s.prepare()){
                try{
                    if(s.awaitCaptureStart()){
                        var start=f.pt();
                        if(s.captureStarted(start)){
                            f.sleep(5000);var end=f.pt();
                            if(s.captureEnded(end)){
                                var proof=s.finishRejectedPrefix(0,List.of(start,end));
                                if(cancel<0){check(proof!=null&&proof.valid()&&f.calls==10,"partial ten clock requests");
                                    check(s.finishRejectedPrefix(0,List.of(start,end))==null&&f.calls==10,"partial one use");}
                                else check(proof==null||!proof.valid(),"cancel rejects partial");
                            }
                        }
                    }
                }catch(InterruptedException e){throw new AssertionError(e);}
            }
            if(cancel>=0)check(f.calls<=cancel,"cancel no subsequent calls");
        }
        for(int mode=0;mode<4;mode++){
            var f=new CaptureBracketSessionCheck.Fake();
            var s=CaptureBracketSessionCheck.session(f);
            check(s.prepare(),"prepare");
            try{check(s.awaitCaptureStart(),"gap");}catch(InterruptedException e){throw new AssertionError(e);}
            var start=f.pt();check(s.captureStarted(start),"start");
            f.sleep(mode==0?31001:5000);var end=f.pt();check(s.captureEnded(end),"end");
            if(mode==1)f.sleep(1000);
            var points=mode==2?List.of(new CaptureClockBracket.Point(start.wall+11,start.mono)):List.of(start,end);
            check(s.finishRejectedPrefix(mode==3?1:0,points)==null&&f.calls==5,"invalid partial before post reads");
        }
    }
    public static void main(String[]args){
        var f=frames();var r=reason(43,EVENT,RECEIPT,557);var n=RejectedPrefixClockNote.bind(r,f);
        check(n!=null&&n.frameIndex==43&&n.event==EVENT,"exact synthetic receipt");
        check(n.describe(proof(950,0)).contains("条件非未来"),"slow phone");
        check(n.describe(proof(0,0)).contains("条件未来"),"true future");
        check(n.describe(proof(557,0)).contains("条件时间不确定"),"ambiguous");
        check(!proof(950,1).valid(),"must have zero market reads");
        check(CaptureClockBracket.audit(p(0),p(5000),group(true,950,100),group(false,950,100),0,List.of(),f).endBounds==null,"full rejects partial");
        for(String bad:List.of(reason(42,EVENT,RECEIPT,557),reason(44,EVENT,RECEIPT,557),reason(43,EVENT+1,RECEIPT,558),reason(43,EVENT,RECEIPT+1,556),reason(43,EVENT,RECEIPT,556),r.replace("周期偏0","周期偏1"),"初始消息核验超时或会话失效，未读取行情"))
            check(RejectedPrefixClockNote.bind(bad,f)==null,"invalid exact receipt");
        check(!CaptureClockBracket.auditRejectedPrefix(p(0),p(5000),group(true,950,100),group(false,0,100),f,0).valid(),"contradictory groups");
        check(!CaptureClockBracket.auditRejectedPrefix(p(0),p(5000),group(true,950,100),group(false,950,301),f,0).valid(),"long RTT");
        check(!CaptureClockBracket.auditRejectedPrefix(p(0),p(5000),group(true,950,100),group(true,950,100),f,0).valid(),"reused group");
        for(int i=0;i<43;i++){var x=new ArrayList<>(f);x.set(i,new CaptureClockBracket.Point(x.get(i).wall+11,x.get(i).mono));check(!CaptureClockBracket.auditRejectedPrefix(p(0),p(5000),group(true,950,100),group(false,950,100),x,0).valid(),"clock discontinuity");}
        for(int offset=-4000;offset<=4000;offset+=8){
            var q=proof(offset,0);check(q.valid(),"valid bound");
            long actual=RECEIPT+offset;var b=q.atRejected(n.receipt);
            check(b.lo<=actual&&actual<=b.hi,"conditional bound");
            if(actual<EVENT)check(!b.past(EVENT),"never assert nonfuture for actual future");
            if(actual>EVENT)check(EVENT<=b.hi,"never assert future for actual past");
        }
        sessionChecks();
        System.out.println("Rejected prefix clock: "+checks+" checks passed (synthetic, diagnostic only)");
    }
}
