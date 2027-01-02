package expo.modules.btclocalanalysis;
import java.util.List;
/** Exact independent reject-only Java arithmetic of the original Python
 * sixteen-probe relative mapping. No clock adjustment, UTC/source/risk/
 * strategy/current authorization. Native owner supplies actual causal
 * timestamps and exact worker context; all prior bounds remain outward. */
final class NtsWorkerMappingResearch {
 static final long SHORT=20000L,QUANT=1000L,AGE=45000000L,HANDOFF=2000000L;
 private static final long MAX_REL=1000000000000000L;
 private static boolean relative(long x){return 0L<=x&&x<=MAX_REL;}
 private static boolean epoch(long x){return 1500000000000L<=x&&x<=9999999999999L;}
 private static long pad(long d){return (Math.abs(d)*100L+999999L)/1000000L;}
 private static boolean bracket(long a,long b,long w0,long w1,long cap){
    return relative(a)&&relative(b)&&b>=a&&b-a<=cap&&epoch(w0)&&epoch(w1)&&w1>=w0&&Math.abs((w1-w0)*1000L-(b-a))<=5000L;
 }
 static final class Sample {
    final String context;final long before,after,wallBefore,wallAfter,perf,wall;
    Sample(String c,long b,long a,long wb,long wa,long perf,long wall){context=c;before=b;after=a;wallBefore=wb;wallAfter=wa;this.perf=perf;this.wall=wall;}
    long[] bounds(long cap){
        if(context==null||context.isEmpty()||context.length()>128||!relative(perf)||!bracket(before,after,wallBefore,wallAfter,cap)||
            !epoch(wall)||wall<wallBefore||wall>wallAfter)return null;
        return new long[]{before-perf-QUANT,after-perf+QUANT};
    }
 }
 static final class Mapping {
    final String context;final Sample anchor;final long low,high;
    private Mapping(String c,Sample a,long lo,long hi){context=c;anchor=a;low=lo;high=hi;}
 }
 static Mapping calibrate(List<Sample> input,String context){
    if(input==null||input.size()!=16||context==null||context.isEmpty()||context.length()>128)return null;
    Sample previous=null,latest=null;int shortCount=0;long[] own=null;
    for(Sample s:input){
        if(s==null||!context.equals(s.context))return null;
        long[] b=s.bounds(1000000L);if(b==null)return null;
        if(previous!=null&&(s.before<=previous.after||s.perf<=previous.perf||s.wall<previous.wall||
            Math.abs((s.wallBefore-previous.wallBefore)*1000L-(s.before-previous.before))>10000L))return null;
        if(s.after-s.before<=SHORT){shortCount++;latest=s;own=b;}
        previous=s;
    }
    if(shortCount<3)return null;
    long l=Long.MIN_VALUE,u=Long.MAX_VALUE;
    for(Sample s:input){
        long d=previous.perf-s.perf;if(d<0||d>AGE)return null;
        long[] b=s.bounds(1000000L);l=Math.max(l,b[0]-pad(d));u=Math.min(u,b[1]+pad(d));
    }
    if(l>u)return null;
    // Use the latest short callback's OWN original interval, not the
    // narrower intersection across calibration observations.
    return new Mapping(context,latest,own[0],own[1]);
 }
 static long[] prior(Mapping m,String c,long perf,long wall,long before,long wallBefore){
    if(m==null||!m.context.equals(c)||!relative(perf)||!relative(before)||!epoch(wall)||!epoch(wallBefore))return null;
    long d=perf-m.anchor.perf;
    if(d<0||d>AGE||before<m.anchor.after||wall<wallBefore||wall-wallBefore>2000L||
        Math.abs((wallBefore-m.anchor.wallBefore)*1000L-(before-m.anchor.before))>10000L)return null;
    long l=Math.max(before,perf+m.low-pad(d)-QUANT),u=perf+m.high+pad(d)+QUANT;
    return l<=u&&u<=before+HANDOFF?new long[]{l,u}:null;
 }
 static long[] actual(Mapping m,String c,long perf,long wall,long before,long after,long wallBefore,long wallAfter){
    if(m==null||!m.context.equals(c)||!relative(perf)||!epoch(wall)||!bracket(before,after,wallBefore,wallAfter,HANDOFF))return null;
    long d=perf-m.anchor.perf;
    if(d<0||d>AGE||before<m.anchor.after||wall<wallBefore||wall>wallAfter||
        Math.abs((wallBefore-m.anchor.wallBefore)*1000L-(before-m.anchor.before))>10000L)return null;
    long l=Math.max(before,perf+m.low-pad(d)-QUANT),u=Math.min(after,perf+m.high+pad(d)+QUANT);
    return l<=u?new long[]{l,u}:null;
 }
 static boolean verify(Mapping m,String c,long perf,long wall,long before,long after,long wallBefore,long wallAfter,long priorLo,long priorHi){
    long[] p=prior(m,c,perf,wall,before,wallBefore);
    return p!=null&&p[0]==priorLo&&p[1]==priorHi&&actual(m,c,perf,wall,before,after,wallBefore,wallAfter)!=null;
 }
 private NtsWorkerMappingResearch(){}
}
