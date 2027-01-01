package expo.modules.btclocalanalysis;
import java.nio.file.*;
import java.util.*;
/** Sanitized actual REST point arithmetic, not live NTS authentication or authority. */
public final class NtsActualRestStampMapCheck {
    static void need(boolean ok,String msg){if(!ok)throw new AssertionError(msg);}
    static long v(String[] a,int i){return Long.parseLong(a[i]);}
    static boolean equal(NtsTimeLedger.Bounds a,NtsTimeLedger.Bounds b){return a!=null&&b!=null&&a.low==b.low&&a.high==b.high;}
    public static void main(String[] args)throws Exception{
        Map<Integer,String[]> samples=new HashMap<>();Map<String,NtsTimeLedger.Bounds> pointMap=new HashMap<>();
        Set<String> stampPairs=new HashSet<>();String g=null,n=null;int segment=0,accepted=0,initial=0,rolling=0,total=0;
        NtsTimeLedger l=null;NtsTimeLedger.AcceptedSliceResearch slice=null;NtsTimeLedger.Point oldPoint=null;NtsTimeLedger.Bounds oldBound=null;
        for(String row:Files.readAllLines(Path.of(args[0]))){
            String[] a=row.split("\\t",-1);
            if(a[0].equals("SEGMENT")){
                if(segment>0){need(initial==38&&rolling==24&&stampPairs.size()==62,"actual first segment coverage");total+=initial+rolling;l.revoke("actual epoch retired");need(slice.point(oldPoint)==null,"retired source inaccessible");}
                segment++;need(v(a,1)==segment&&segment<=2,"segment");g=a[2];n=a[3];samples.clear();pointMap.clear();stampPairs.clear();slice=null;oldPoint=null;oldBound=null;accepted=initial=rolling=0;l=new NtsTimeLedger();l.begin(g,n);continue;
            }
            if(a[0].equals("S")){need(a.length==14&&samples.put((int)v(a,1),a)==null,"sample");continue;}
            need(a[0].equals("R")&&a.length==15,"actual REST stamp row");
            int first=(int)v(a,5),count=(int)v(a,6);long cw=v(a,7),cm=v(a,8);
            need(count>=accepted&&count-first>=3&&count-first<=12,"exact source slice");
            for(int k=accepted;k<count;k++){
                String[] s=samples.get(k);need(s!=null,"actual already delivered sample absent");
                NtsTimeLedger.Sample x=new NtsTimeLedger.Sample(g,s[2],n,v(s,3),v(s,4),v(s,5),v(s,6),v(s,7),v(s,8),v(s,9),v(s,10),v(s,11));
                need(v(s,12)<=cw&&v(s,13)<=cm&&l.accept(x,new NtsTimeLedger.Point(v(s,12),v(s,13)),n),"exact original native receipt");
            }
            if(slice!=null&&count>accepted)need(equal(slice.point(oldPoint),oldBound),"later delivery changed earlier source stamp");
            accepted=count;NtsTimeLedger.Point captured=new NtsTimeLedger.Point(cw,cm);
            if(slice==null||slice.first!=first||slice.count!=count||!captured.equals(slice.captured)){
                need(l.current(captured,n)!=null,"native current original source");
                slice=l.sealAcceptedSliceResearch(g,n,first,count,captured);need(slice!=null,"actual sealed slice");
            }
            NtsTimeLedger.Point q=new NtsTimeLedger.Point(v(a,9),v(a,10));NtsTimeLedger.Bounds got=slice.point(q),want=new NtsTimeLedger.Bounds(v(a,11),v(a,12));
            need(equal(got,want)&&v(a,13)<=got.low&&got.high<=v(a,14),"exact actual REST stamp native vs Python mismatch");
            String k=q.wall+":"+q.elapsed;NtsTimeLedger.Bounds prior=pointMap.putIfAbsent(k,got);need(prior==null||equal(prior,got),"immutable native stamp changed");
            stampPairs.add(got.low+":"+got.high);
            if(a[2].equals("initial"))initial++;else{need(a[2].equals("rolling"),"actual REST stage");rolling++;}
            oldPoint=q;oldBound=got;
        }
        need(segment==2&&initial==38&&rolling==24&&stampPairs.size()==62,"actual second segment coverage");
        total+=initial+rolling;need(total==124,"all actual REST stamps");l.revoke("actual epoch retired");need(slice.point(oldPoint)==null,"retired source inaccessible");
        System.out.println("ACTUAL REST STAMP MAP 124 exact native/Python original pairs; two retired epochs, no auth/current/strategy");
    }
}
