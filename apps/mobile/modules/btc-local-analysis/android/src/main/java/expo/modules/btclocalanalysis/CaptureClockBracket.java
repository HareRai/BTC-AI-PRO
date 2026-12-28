package expo.modules.btclocalanalysis;

import java.util.List;

/** Offline-only conditional capture time proof. Does not authorize actual
 * market readiness. Drift is an explicit experimental assumption, not a
 * certified device or exchange time specification. Raw values stay unchanged.
 */
final class CaptureClockBracket {
    static final long GAP=3500L, GROUP=30000L, CAPTURE=95000L;
    private static final long QUANTIZATION_AND_MARGIN=27L;
    static final class Point {
        final long wall,mono;
        Point(long wall,long mono){this.wall=wall;this.mono=mono;}
    }
    static final class Bounds {
        final long lo,hi;
        Bounds(long lo,long hi){this.lo=lo;this.hi=hi;}
        boolean past(long event){return epoch(event)&&event<=lo;}
        boolean fresh(long event,long ttl){return ttl>=0&&past(event)&&hi-event<=ttl;}
        boolean scheduled(long event){return epoch(event)&&event>hi;}
        boolean boundary(long step,long phase,long expected) {
            if(step<=0||step>604800000L||phase<0||phase>=step||!epoch(expected))return false;
            return Math.floorDiv(lo-phase,step)*step+phase==expected &&
                   Math.floorDiv(hi-phase,step)*step+phase==expected;
        }
    }
    static final class Result {
        final Point start,end;
        final Bounds endBounds;
        final String reason;
        Result(Point start,Point end,Bounds b,String reason){this.start=start;this.end=end;endBounds=b;this.reason=reason;}
        Bounds at(Point p){
            if(endBounds==null||!continuous(start,p)||p.mono<start.mono||p.mono>end.mono||
                p.wall<start.wall||p.wall>end.wall)return null;
            long d=p.mono-end.mono,pad=drift(d);
            return new Bounds(endBounds.lo+d-pad,endBounds.hi+d+pad);
        }
    }
    private static boolean epoch(long t){return t>=1500000000000L&&t<=9999999999999L;}
    private static boolean valid(Point p){return p!=null&&epoch(p.wall)&&p.mono>=0&&p.mono<Long.MAX_VALUE-GROUP;}
    private static boolean continuous(Point a,Point b){
        if(!valid(a)||!valid(b))return false;
        long dm=b.mono-a.mono,dw=b.wall-a.wall;
        return dm>=-GROUP&&dm<=CAPTURE+GROUP&&Math.abs(dw-dm)<=10L;
    }
    private static long drift(long delta){return (Math.abs(delta)+9999L)/10000L;}
    private static Result reject(Point start,Point end,String reason){return new Result(start,end,null,reason);}
    static Result audit(Point start,Point end,List<ClockEvidence.Sample> pre,List<ClockEvidence.Sample> post,
                        int attempts,List<RestClockLedger.Entry> rest,List<Point> frames){
        return auditCommon(start,end,pre,post,attempts,rest,frames,false);
    }
    // Distinct diagnostic-only scope. No REST reads are made on an original
    // prefix rejection. A partial result never replaces full audit().
    static final class RejectedPrefix {
        private final Result conditional;
        private RejectedPrefix(Result result){conditional=result;}
        String reason(){return conditional.reason;}
        boolean valid(){return conditional.endBounds!=null;}
        Bounds atRejected(Point p){return conditional.at(p);}
    }
    static boolean validRejectedPrefixCoordinates(Point start,Point end,List<Point> exactPrefix,int attempts){
        if(attempts!=0||!continuous(start,end)||end.mono<start.mono||end.wall<start.wall||
            end.mono-start.mono>31000L||end.wall-start.wall>=CAPTURE||
            exactPrefix==null||exactPrefix.isEmpty()||exactPrefix.size()>4096)return false;
        Point last=start;
        for(Point p:exactPrefix){
            if(!continuous(start,p)||p.mono<last.mono||p.wall<last.wall||p.mono>end.mono||p.wall>end.wall)
                return false;
            last=p;
        }
        return true;
    }
    static RejectedPrefix auditRejectedPrefix(Point start,Point end,List<ClockEvidence.Sample> pre,
            List<ClockEvidence.Sample> post,List<Point> exactPrefix,int attempts){
        return new RejectedPrefix(auditCommon(start,end,pre,post,attempts,java.util.Collections.emptyList(),exactPrefix,true));
    }
    private static Result auditCommon(Point start,Point end,List<ClockEvidence.Sample> pre,
            List<ClockEvidence.Sample> post,int attempts,List<RestClockLedger.Entry> rest,List<Point> frames,
            boolean rejectedPrefix){
        if(!continuous(start,end)||end.mono<start.mono||end.mono-start.mono>=CAPTURE||
            end.wall<start.wall||end.wall-start.wall>=CAPTURE)
            return reject(start,end,"采集时钟不连续或超时");
        if(rejectedPrefix) {
            if(rest==null||!rest.isEmpty()||!validRejectedPrefixCoordinates(start,end,frames,attempts))
                return reject(start,end,"前检拒绝证据范围异常");
        }else if(RestClockLedger.audit(start.wall,start.mono,end.wall,end.mono,attempts,rest).verified!=RestClockLedger.COUNT)
            return reject(start,end,"19路REST证据不完整");
        if(frames==null||frames.isEmpty()||frames.size()>(rejectedPrefix?4096:20000))return reject(start,end,"行情时点不完整");
        Point last=start;
        for(Point p:frames){
            if(!continuous(start,p)||p.mono<last.mono||p.wall<last.wall||
               p.mono>end.mono||p.wall>end.wall)
                return reject(start,end,"行情时点不连续");
            last=p;
        }
        if(pre==null||post==null||pre.size()<3||pre.size()>5||post.size()<3||post.size()>5)
            return reject(start,end,"采集前后样本不足");
        long lo=Long.MIN_VALUE,hi=Long.MAX_VALUE;
        for(int group=0;group<2;group++){
            List<ClockEvidence.Sample> samples=group==0?pre:post;
            // Each independently timed group must meet the existing sample
            // validation, not merely have widened intervals overlap.
            if(ClockEvidence.assess(samples)==null)return reject(start,end,"本组时钟响应冲突或延迟过长");
            long previousEnd=-1L;
            int shortReads=0;
            for(ClockEvidence.Sample s:samples){
                Point a=new Point(s.send,s.monoSend), b=new Point(s.receive,s.monoReceive);
                if(!continuous(start,a)||!continuous(start,b))return reject(start,end,"跨采集时钟不连续");
                if(group==0){
                    if(a.mono<start.mono-GROUP||b.mono>start.mono-GAP)return reject(start,end,"前置样本不在本次窗口");
                }else if(a.mono<end.mono+GAP||b.mono>end.mono+GROUP)
                    return reject(start,end,"后置样本不在本次窗口");
                if(previousEnd>=0&&a.mono-previousEnd<GAP)return reject(start,end,"样本请求间隔不足");
                previousEnd=b.mono;
                if(s.monoReceive-s.monoSend>300)continue;
                shortReads++;
                long pad=QUANTIZATION_AND_MARGIN+drift(Math.max(
                    Math.abs(end.mono-a.mono),Math.abs(end.mono-b.mono)));
                lo=Math.max(lo,s.server+end.mono-b.mono-pad);
                hi=Math.min(hi,s.server+end.mono-a.mono+pad);
            }
            if(shortReads<3)return reject(start,end,"低延迟样本不足");
        }
        if(lo>hi||hi-lo>300L||lo<end.wall-5000L||hi>end.wall+5000L)
            return reject(start,end,"前后区间冲突或过宽");
        return new Result(start,end,new Bounds(lo,hi),rejectedPrefix?"前检拒绝：仅部分时钟证据，不是完整行情准入":"条件时钟证据完整（离线实验，不放行）");
    }
}
