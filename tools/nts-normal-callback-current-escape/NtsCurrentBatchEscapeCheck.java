package expo.modules.btclocalanalysis;
import java.nio.file.*;
import java.util.*;
/** Offline archived receipt arithmetic only. Original provider performed
 * NTS authentication; this cannot recreate live authority or publication. */
public final class NtsCurrentBatchEscapeCheck {
 static long n(String[] a,int i){return Long.parseLong(a[i]);}
 static void need(boolean ok,String why){if(!ok)throw new AssertionError(why);}
 static final class F {
  final NtsTimeLedger ledger=new NtsTimeLedger();
  final NtsFixedSessionStudy fixed;
  final NtsFixedSessionStudy.Batch batch;
  final String net;
  F(List<String> lines)throws Exception{
   String[] id=lines.get(0).split("\t");net=id[1];ledger.begin(id[0],net);int count=0;NtsFixedSessionStudy f=null;
   for(String ln:lines.subList(1,lines.size())){
    String[] a=ln.split("\t");need(a.length==12,"sample shape");
    NtsTimeLedger.Sample r=new NtsTimeLedger.Sample(id[0],a[0],net,n(a,1),n(a,2),n(a,3),n(a,4),n(a,5),n(a,6),n(a,7),n(a,8),n(a,9));
    need(ledger.accept(r,new NtsTimeLedger.Point(n(a,10),n(a,11)),net),"actual receipt "+count+" "+ledger.reason());
    if(++count==3){
     f=NtsFixedSessionStudy.open(ledger,net,id[0],1L,new NtsTimeLedger.Point(1798871171632L,169002L),new NtsTimeLedger.Point(1798871171633L,169003L),20L);
     need(f!=null,"reconstructed original opening envelope");
    }
   }
   need(count==150&&f!=null,"receipt count");fixed=f;
   batch=f.verify(1L,net,Collections.singletonList(new NtsTimeLedger.Point(1798874132941L,3130311L)),new NtsTimeLedger.Point(1798874132942L,3130311L));
   need(batch!=null&&batch.fixed.low==1798871171748L&&batch.fixed.high==1798871171898L,"exact archived fixed envelope");
  }
 }
 static NtsTimeLedger.Point p(long e){return new NtsTimeLedger.Point(1798874132941L+e-3130311L,e);}
 public static void main(String[] args)throws Exception{
  List<String> lines=Files.readAllLines(Path.of(args[0]));
  F f=new F(lines);
  need(f.fixed.currentBatch(f.batch,p(3130335L),f.net),"exact equality accepted");
  need(!f.fixed.currentBatch(f.batch,p(3130336L),f.net)&&f.fixed.revoked(),"actual 1ms drift edge revoked");
  need(f.fixed.cutoffDiagnostic().equals("current batch fixed escape actual=[1798874133081,1798874133195] fixed=[1798874133082,1798874133232]"),"numeric exact escape receipt");
  need(!f.fixed.currentBatch(f.batch,p(3130337L),f.net)&&!f.fixed.cutoffDiagnostic().startsWith("current batch fixed escape"),"old consumed proof cannot repeat escape");
  f=new F(lines);need(!f.fixed.currentBatch(f.batch,p(3130335L),"foreign")&&f.fixed.revoked()&&!f.fixed.cutoffDiagnostic().startsWith("current batch fixed escape"),"wrong network never escape");
  f=new F(lines);need(!f.fixed.currentBatch(f.batch,p(3132312L),f.net)&&f.fixed.revoked()&&!f.fixed.cutoffDiagnostic().startsWith("current batch fixed escape"),"expired batch never escape");
  f=new F(lines);need(!f.fixed.currentBatch(f.batch,new NtsTimeLedger.Point(1798874133000L,3130333L),f.net)&&f.fixed.revoked()&&!f.fixed.cutoffDiagnostic().startsWith("current batch fixed escape"),"raw discontinuity never escape");
  f=new F(lines);f.ledger.revoke("test revoked reference");need(!f.fixed.currentBatch(f.batch,p(3130335L),f.net)&&!f.fixed.cutoffDiagnostic().startsWith("current batch fixed escape"),"revoked source never escape");
  f=new F(lines);need(!f.fixed.currentBatch(null,p(3130335L),f.net)&&!f.fixed.cutoffDiagnostic().startsWith("current batch fixed escape"),"missing batch never escape");
  System.out.println("CURRENT_BATCH_ESCAPE_CONTROLS_PASS archived exact 1ms arithmetic plus non-escape controls; not live source recovery");
 }
}
