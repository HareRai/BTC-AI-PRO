package expo.modules.btclocalanalysis;
import java.util.Arrays;
import java.util.Collections;
/** Synthetic arithmetic controls for refusal labels only; no source/market. */
public final class NtsProofDiagnosticCheck {
    private static final long W=1798790000000L,M=100000L;
    private static final String G="synthetic_generation",N="synthetic_network";
    private static NtsTimeLedger.Point p(long d){return new NtsTimeLedger.Point(W+d,M+d);}
    private static void need(boolean okay,String code){if(!okay)throw new AssertionError(code);}
    private static void add(NtsTimeLedger l,int i,long half){
        long d=20000L*i;NtsTimeLedger.Point q=p(d);
        NtsTimeLedger.Sample s=new NtsTimeLedger.Sample(G,String.format("%064x",i+1),N,q.wall,q.elapsed,q.wall-half,q.wall+half,q.wall,q.elapsed,q.wall);
        need(l.accept(s,p(d+1),N),"synthetic sample "+i+" "+l.reason());
    }
    private static final class Fixture {
        final NtsTimeLedger ledger=new NtsTimeLedger();final NtsFixedSessionStudy fixed;
        Fixture(){ledger.begin(G,N);for(int i=0;i<3;i++)add(ledger,i,5L);fixed=NtsFixedSessionStudy.open(ledger,N,G,1L,p(42000L),p(42001L),20L);need(fixed!=null,"synthetic fixed");}
    }
    public static void main(String[] args){
        Fixture f=new Fixture();need(f.fixed.verify(1L,N,Arrays.asList(p(42001L),p(42002L)),p(42003L))!=null,"same valid proof");
        f=new Fixture();need(f.fixed.verify(2L,N,Collections.singletonList(p(42001L)),p(42002L))==null&&f.fixed.cutoffDiagnostic().startsWith("verify identity/raw list refusal"),"wrong session refused");
        need(f.fixed.verify(1L,N,Collections.singletonList(p(42001L)),p(42002L))==null&&f.fixed.cutoffDiagnostic().equals("verify already revoked"),"already revoked refused");
        f=new Fixture();need(f.fixed.verify(1L,N,Collections.singletonList(p(41999L)),p(42002L))==null&&f.fixed.cutoffDiagnostic().startsWith("verify raw fixed origin/order refusal"),"before origin refused");
        f=new Fixture();need(f.fixed.verify(1L,N,Arrays.asList(p(42001L),new NtsTimeLedger.Point(W+42050L,M+42002L)),p(42060L))==null&&f.fixed.cutoffDiagnostic().contains("raw capture discontinuity"),"ledger discontinuity refused");
        f=new Fixture();add(f.ledger,3,60L);need(f.fixed.verify(1L,N,Collections.singletonList(p(60002L)),p(60003L))==null&&f.fixed.cutoffDiagnostic().startsWith("verify hull escape"),"fixed enclosure escaped");
        System.out.println("SYNTHETIC_PROOF_DIAGNOSTIC_PASS original valid and five refusal checks; no market or publication");
    }
}
