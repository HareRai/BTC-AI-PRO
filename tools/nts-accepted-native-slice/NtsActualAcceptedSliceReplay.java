package expo.modules.btclocalanalysis;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.HashMap;

/** Offline replay of original already public sanitized actual evidence. No
 * cryptographic authentication, current authorization, market or strategy. */
public final class NtsActualAcceptedSliceReplay {
    static void need(boolean ok,String reason){if(!ok)throw new AssertionError(reason);}
    static long v(String[] a,int i){return Long.parseLong(a[i]);}
    static NtsTimeLedger.Bounds bound(String[] a,int i){return new NtsTimeLedger.Bounds(v(a,i),v(a,i+1));}
    static boolean equal(NtsTimeLedger.Bounds a,NtsTimeLedger.Bounds b){return a!=null&&b!=null&&a.low==b.low&&a.high==b.high;}
    static boolean inside(NtsTimeLedger.Bounds a,NtsTimeLedger.Bounds b){return a!=null&&b!=null&&a.valid()&&b.valid()&&b.low<=a.low&&a.high<=b.high;}
    public static void main(String[] args)throws Exception{
        Map<Integer,String[]> samples=new HashMap<>();
        String g=null,n=null;int segment=0,points=0,total=0,accepted=0,checkedOld=0;
        NtsTimeLedger l=null;NtsTimeLedger.AcceptedSliceResearch slice=null;
        NtsTimeLedger.Point oldPoint=null;NtsTimeLedger.Bounds oldExpected=null;
        for(String line:Files.readAllLines(Path.of(args[0]))){
            String[] a=line.split("\\t",-1);
            if(a[0].equals("SEGMENT")){
                if(segment>0){
                    need(points==1296,"first callback count");total+=points;l.revoke("exact archived turnover");
                    need(slice.point(oldPoint)==null,"old epoch slice inaccessible after actual retirement");
                }
                segment++;need(a.length==4&&v(a,1)==segment&&segment<=2,"segment identity");
                g=a[2];n=a[3];samples.clear();points=0;accepted=0;slice=null;oldPoint=null;oldExpected=null;l=new NtsTimeLedger();l.begin(g,n);continue;
            }
            if(a[0].equals("S")){
                need(segment>0&&a.length==14,"sanitized exact sample shape");
                need(samples.put((int)v(a,1),a)==null,"same native index duplicate");continue;
            }
            need(a[0].equals("P")&&a.length==19&&segment>0,"actual callback point shape");
            int first=(int)v(a,2),count=(int)v(a,3);
            long cw=v(a,4),cm=v(a,5),wall=v(a,6),low=v(a,7),high=v(a,8);
            need(count-first>=3&&count-first<=12&&high>=low&&high-low<=20,"original proof slice/coordinate");
            need(count>=accepted,"original native accepted count cannot reverse");
            // Exact original provider-delivered slice, NOT later source rows.
            // The original native ledger validates each public receipt's
            // sample math/lineage/OS/delivery, but cannot reauthenticate NTS.
            for(int k=accepted;k<count;k++){
                String[] s=samples.get(k);need(s!=null,"missing originally delivered sample");
                NtsTimeLedger.Sample x=new NtsTimeLedger.Sample(g,s[2],n,
                    v(s,3),v(s,4),v(s,5),v(s,6),v(s,7),v(s,8),v(s,9),v(s,10),v(s,11));
                need(v(s,12)<=cw&&v(s,13)<=cm,"receipt after exact original dispatch cutoff");
                need(l.accept(x,new NtsTimeLedger.Point(v(s,12),v(s,13)),n),"native original source sample: "+l.reason());
            }
            if(slice!=null&&count>accepted){
                need(equal(slice.point(oldPoint),oldExpected),"later real delivered sample changed old sealed point");checkedOld++;
            }
            accepted=count;
            NtsTimeLedger.Point captured=new NtsTimeLedger.Point(cw,cm);
            if(slice==null||slice.first!=first||slice.count!=count||!captured.equals(slice.captured)){
                need(l.current(captured,n)!=null,"original captured source currency arithmetic");
                slice=l.sealAcceptedSliceResearch(g,n,first,count,captured);
                need(slice!=null,"exact original delivered slice sealing");
            }
            NtsTimeLedger.Point lo=new NtsTimeLedger.Point(wall,low),hi=new NtsTimeLedger.Point(wall,high);
            NtsTimeLedger.Bounds left=slice.point(lo),right=slice.point(hi);
            need(equal(left,bound(a,9))&&equal(right,bound(a,11)),"original prior exact endpoint mismatch at "+segment+"/"+a[1]);
            NtsTimeLedger.Bounds[] same=slice.sameEarliest(lo,hi);
            NtsTimeLedger.Bounds outer0=bound(a,13),outer1=bound(a,15);
            need(same!=null&&inside(left,outer0)&&inside(right,outer1)&&inside(same[0],outer0)&&inside(same[1],outer1),"original fixed containment");
            long d=high-low;
            long x=Math.min(Math.min(same[0].low,same[1].low-d),left.low);
            long y=Math.max(Math.max(same[0].high+d,same[1].high),right.high);
            need(outer0.low<=x&&x<=left.low&&right.high<=y&&y<=outer1.high,"exact prior union fixed enclosure");
            need(x==v(a,17)&&y==v(a,18),"native vs Python actual mapped prior union at "+segment+"/"+a[1]);oldPoint=hi;oldExpected=right;points++;
        }
        need(segment==2&&points==434,"second callback count");total+=points;
        need(total==1730&&checkedOld>30,"all actual callback receipts and later delivery controls");
        l.revoke("exact archived source end");need(slice.point(oldPoint)==null,"old epoch inaccessible");
        System.out.println("ACTUAL_SANITIZED_ACCEPTED_SLICE_MATCH "+total+" callbacks, "+checkedOld+" later receipt immutability checks, two isolated sources; no NTS reauthentication, current authority, UI or APK");
    }
}
