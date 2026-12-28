package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.List;
import java.util.Collections;
import java.util.function.BooleanSupplier;

/** Isolated, one-use coordinator prototype; no sockets, Android controls, market
 * approval, or publication. A caller must supply its existing foreground lease,
 * shared quota, cancellable authenticated transport, and monotonic clock.
 * It is deliberately not wired into the live pane in this experiment.
 */
final class CaptureBracketSession {
    interface Clock { long wall(); long elapsed(); void sleep(long duration)throws InterruptedException; }
    interface Reader { ClockEvidence.Sample read(long deadline)throws Exception; }
    enum State { NEW, PREPARED, CAPTURING, CAPTURED, COMPLETE, FAILED }
    private final Clock clock;
    private final Reader reader;
    private final BooleanSupplier active,quota;
    private State state=State.NEW;
    private List<ClockEvidence.Sample> pre,post;
    static final class FullReferenceSamples{
        final List<ClockEvidence.Sample> pre,post;
        FullReferenceSamples(List<ClockEvidence.Sample> pre,List<ClockEvidence.Sample> post){
            this.pre=List.copyOf(pre);this.post=List.copyOf(post);
        }
    }
    private FullReferenceSamples referenceSamples;
    List<ClockEvidence.Sample> provisionalSamples(){
        return state==State.CAPTURING&&available()&&pre!=null?List.copyOf(pre):null;
    }
    FullReferenceSamples takeFullReferenceSamples(){
        if(state!=State.COMPLETE||!available()){referenceSamples=null;return null;}
        var result=referenceSamples;referenceSamples=null;return result;
    }
    private CaptureClockBracket.Point start,end;
    private String reason="";
    CaptureBracketSession(Clock clock,Reader reader,BooleanSupplier active,BooleanSupplier quota){
        this.clock=clock;this.reader=reader;this.active=active;this.quota=quota;
    }
    State state(){return state;}
    String reason(){return reason;}
    private boolean fail(String msg){state=State.FAILED;reason=msg;pre=null;post=null;referenceSamples=null;return false;}
    private boolean available(){return active!=null&&quota!=null&&active.getAsBoolean()&&quota.getAsBoolean();}
    private CaptureClockBracket.Point now(){return new CaptureClockBracket.Point(clock.wall(),clock.elapsed());}
    private static boolean sane(CaptureClockBracket.Point p){return p!=null&&p.wall>=1500000000000L&&p.wall<=9999999999999L&&p.mono>=0&&p.mono<Long.MAX_VALUE-155000L;}
    private static boolean continuous(CaptureClockBracket.Point a,CaptureClockBracket.Point b){
        return sane(a)&&sane(b)&&b.wall>=a.wall&&b.mono>=a.mono&&b.mono-a.mono<=155000L&&
            Math.abs((b.wall-a.wall)-(b.mono-a.mono))<=10L;
    }
    private List<ClockEvidence.Sample> collect(long next,long until)throws Exception{
        if(clock==null||reader==null)return null;
        var rows=new ArrayList<ClockEvidence.Sample>();
        var begin=now();
        if(!sane(begin)||next<0||until<=Math.max(next,begin.mono)||until-begin.mono>30000L)return null;
        var prior=begin;
        for(int i=0;i<5;i++){
            while(true){
                if(!available())return null;
                var p=now();
                if(!continuous(begin,p)||!continuous(prior,p)||p.mono>=until)return null;
                prior=p;
                if(p.mono>=next)break;
                clock.sleep(Math.min(100L,next-p.mono));
            }
            var request=now();
            if(!continuous(prior,request)||!available()||until-request.mono<100L)return null;
            long cap=Math.min(until,request.mono+8000L);
            // Only one actual invocation per iteration. No automatic retry.
            ClockEvidence.Sample sample=reader.read(cap);
            var finished=now();
            if(!available()||sample==null||!continuous(request,finished)||finished.mono>=until||
                finished.mono>cap||sample.monoSend<request.mono||sample.monoReceive>finished.mono||
                !continuous(request,new CaptureClockBracket.Point(sample.send,sample.monoSend))||
                !continuous(new CaptureClockBracket.Point(sample.receive,sample.monoReceive),finished))return null;
            rows.add(sample);
            next=finished.mono+CaptureClockBracket.GAP;
            prior=finished;
        }
        return ClockEvidence.assess(rows)==null?null:Collections.unmodifiableList(new ArrayList<>(rows));
    }
    boolean prepare(){
        if(state!=State.NEW)return fail("前置样本状态不符");
        if(!available()||clock==null||reader==null)return fail("任务/配额不可用");
        try{
            var t=now();if(!sane(t))return fail("时钟异常");
            pre=collect(t.mono,t.mono+30000L);
            if(pre==null)return fail("前置时间证据不足");
            state=State.PREPARED;return true;
        }catch(InterruptedException e){Thread.currentThread().interrupt();return fail("已取消");}
         catch(Exception e){return fail("前置读取失败");}
    }
    /** The original socket is not started until the last pre response has
     * been separated by the required gap, and the earliest pre sample can
     * still cover its real onOpen timestamp. No API requests during waiting. */
    boolean awaitCaptureStart()throws InterruptedException{
        if(state!=State.PREPARED||!available())return fail("前置证据状态无效");
        var first=pre.get(0);var last=pre.get(pre.size()-1);
        var anchor=new CaptureClockBracket.Point(last.receive,last.monoReceive);
        int waits=0;
        while(available()){
            var t=now();
            if(!continuous(anchor,t)||t.mono-first.monoSend>CaptureClockBracket.GROUP)
                return fail("前置证据已过期");
            long remaining=last.monoReceive+CaptureClockBracket.GAP-t.mono;
            if(remaining<=0)return true;
            if(++waits>40)return fail("前置等待时钟停滞");
            clock.sleep(Math.min(100L,remaining));
        }
        return fail("取消或额度不足");
    }
    /** No request is sent here. Caller supplies actual socket capture start. */
    boolean captureStarted(CaptureClockBracket.Point actual){
        if(state!=State.PREPARED||!available()||!sane(actual))return fail("采集起点状态异常");
        var first=pre.get(0);var last=pre.get(pre.size()-1);var p=now();
        if(!continuous(new CaptureClockBracket.Point(last.receive,last.monoReceive),actual)||
            !continuous(actual,p)||p.mono-actual.mono>1000L||
            actual.mono-last.monoReceive<CaptureClockBracket.GAP||
            actual.mono-first.monoSend>CaptureClockBracket.GROUP)return fail("前置证据未覆盖实际采集");
        start=actual;state=State.CAPTURING;return true;
    }
    /** Must freeze exact session before post; REST/WS result not mutated. */
    boolean captureEnded(CaptureClockBracket.Point actual){
        if(state!=State.CAPTURING||!available()||!continuous(start,actual)||
           actual.mono-start.mono>=CaptureClockBracket.CAPTURE)return fail("采集终点异常");
        var p=now();if(!continuous(actual,p)||p.mono-actual.mono>=1000L)return fail("采集终点已过期");
        end=actual;state=State.CAPTURED;return true;
    }
    /** Separate terminal diagnostic for a DENIED prefix only. The caller has
     * stopped the WS and the main REST path; there is no market authority. */
    CaptureClockBracket.RejectedPrefix finishRejectedPrefix(int attempts,List<CaptureClockBracket.Point> exactPrefix){
        if(state!=State.CAPTURED||!available()||
           !CaptureClockBracket.validRejectedPrefixCoordinates(start,end,exactPrefix,attempts)){
            fail("前检拒绝时钟证据不可用");return null;
        }
        try{
            var t=now();if(!continuous(end,t)||t.mono-end.mono>=1000L){fail("后置核验启动过晚");return null;}
            post=collect(end.mono+CaptureClockBracket.GAP,end.mono+CaptureClockBracket.GROUP);
            if(post==null){fail("后置时间证据不足");return null;}
            var result=CaptureClockBracket.auditRejectedPrefix(start,end,pre,post,exactPrefix,attempts);
            if(!result.valid()){fail(result.reason());return result;}
            state=State.COMPLETE;reason=result.reason();pre=null;post=null;return result;
        }catch(InterruptedException e){Thread.currentThread().interrupt();fail("已取消");return null;}
         catch(Exception e){fail("后置读取失败");return null;}
    }
    CaptureClockBracket.Result finish(int attempts,List<RestClockLedger.Entry> rest,List<CaptureClockBracket.Point> frames){
        if(state!=State.CAPTURED||!available()){fail("未完成实际采集或配额不可用");return null;}
        try{
            var t=now();if(!continuous(end,t)||t.mono-end.mono>=1000L){fail("后置核验启动过晚");return null;}
            post=collect(end.mono+CaptureClockBracket.GAP,end.mono+CaptureClockBracket.GROUP);
            if(post==null){fail("后置时间证据不足");return null;}
            var result=CaptureClockBracket.audit(start,end,pre,post,attempts,rest,frames);
            if(result.endBounds==null){fail(result.reason);return result;}
            referenceSamples=new FullReferenceSamples(pre,post);
            state=State.COMPLETE;reason=result.reason;pre=null;post=null;return result;
        }catch(InterruptedException e){Thread.currentThread().interrupt();fail("已取消");return null;}
         catch(Exception e){fail("后置读取失败");return null;}
    }
}
