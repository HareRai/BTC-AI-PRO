package expo.modules.btclocalanalysis;
import java.util.ArrayList;
import java.util.List;
import java.nio.file.Files;
import java.nio.file.Path;
public final class NtsWorkerMappingCheck {
 static void need(boolean ok,String reason){if(!ok)throw new AssertionError(reason);}
 static long v(String[] a,int i){return Long.parseLong(a[i]);}
 static void synthetic(){
    long W=1798790000000L,M=10000000L,O=2000000L;
    String g="synthetic_worker";List<NtsWorkerMappingResearch.Sample> q=new ArrayList<>();
    for(int i=0;i<16;i++){
        long before=M+i*100000L,wall=W+i*100L,delay=i==15?25000L:2000L;
        q.add(new NtsWorkerMappingResearch.Sample(g,before,before+delay,wall,wall+delay/1000L,before-O+1000L,wall+1));
    }
    NtsWorkerMappingResearch.Mapping m=NtsWorkerMappingResearch.calibrate(q,g);
    need(m!=null&&m.anchor==q.get(14)&&m.low==O-2000&&m.high==O+2000,"latest own short bracket, wide final is reject-only");
    long b=M+1600000L,w=W+1600L,perf=b-O+1000L;
    long[] p=NtsWorkerMappingResearch.prior(m,g,perf,w+1,b,w);
    long[] a=NtsWorkerMappingResearch.actual(m,g,perf,w+1,b,b+1000L,w,w+1);
    need(p!=null&&a!=null&&p[1]>a[1]&&NtsWorkerMappingResearch.verify(m,g,perf,w+1,b,b+1000L,w,w+1,p[0],p[1]),"original forward bound retained despite narrower actual callback");
    need(!NtsWorkerMappingResearch.verify(m,g,perf,w+1,b,b+1000L,w,w+1,a[0],a[1]),"retroactive narrower refused");
    need(NtsWorkerMappingResearch.prior(m,"foreign",perf,w+1,b,w)==null,"foreign context refused");
    need(NtsWorkerMappingResearch.prior(m,g,perf+45000001L,w+45001,b+45000001L,w+45000)==null,"stale mapping refused");
    need(NtsWorkerMappingResearch.actual(m,g,perf,w+3,b,b+1000L,w,w+1)==null,"worker wall outside actual callback refused");
    need(NtsWorkerMappingResearch.calibrate(q.subList(0,15),g)==null,"missing probe refused");
    q.set(15,q.get(14));need(NtsWorkerMappingResearch.calibrate(q,g)==null,"duplicate probe refused");
    System.out.println("SYNTHETIC_NATIVE_WORKER_MAPPING_PASS original 16-probe and causal callback controls");
 }
 public static void main(String[] args)throws Exception{
    synthetic();
    if(args.length==0)return;
    int segment=0,cal=0,checks=0,totalCal=0,totalChecks=0;
    List<NtsWorkerMappingResearch.Sample> probes=new ArrayList<>();
    NtsWorkerMappingResearch.Mapping m=null;
    for(String row:Files.readAllLines(Path.of(args[0]))){
        String[] t=row.split("\\t",-1);
        if("SEGMENT".equals(t[0])){
            if(segment>0){need(cal==28&&checks==1296&&probes.isEmpty(),"first actual segment counts");totalCal+=cal;totalChecks+=checks;}
            segment++;need(v(t,1)==segment&&segment<=2,"segment order");cal=checks=0;probes.clear();m=null;continue;
        }
        if("S".equals(t[0])){
            need(t.length==8&&probes.size()<16,"exact native probe");
            probes.add(new NtsWorkerMappingResearch.Sample(t[1],v(t,2),v(t,3),v(t,4),v(t,5),v(t,6),v(t,7)));continue;
        }
        if("C".equals(t[0])){
            need(t.length==7&&probes.size()==16,"exact calibration receipt");
            m=NtsWorkerMappingResearch.calibrate(probes,t[1]);need(m!=null&&m.anchor.before==v(t,2)&&m.anchor.after==v(t,3)&&m.anchor.perf==v(t,4)&&m.low==v(t,5)&&m.high==v(t,6),"exact original calibration mismatch");
            probes.clear();cal++;continue;
        }
        need("P".equals(t[0])&&t.length==12&&m!=null&&probes.isEmpty(),"actual mapped worker callback");
        need(NtsWorkerMappingResearch.verify(m,t[1],v(t,2),v(t,3),v(t,4),v(t,5),v(t,6),v(t,7),v(t,8),v(t,9)),"original actual prior and callback mismatch");
        long[] a=NtsWorkerMappingResearch.actual(m,t[1],v(t,2),v(t,3),v(t,4),v(t,5),v(t,6),v(t,7));
        need(a!=null&&a[0]==v(t,10)&&a[1]==v(t,11),"original causal intersection mismatch");checks++;
    }
    need(segment==2&&cal==10&&checks==434&&probes.isEmpty(),"second actual segment counts");
    totalCal+=cal;totalChecks+=checks;need(totalCal==38&&totalChecks==1730,"actual map coverage");
    System.out.println("ACTUAL_ARCHIVED_NATIVE_MAPPING_MATCH "+totalCal+" original calibration sets, "+totalChecks+" causal callback and prior bounds; no current authority or APK");
 }
}
