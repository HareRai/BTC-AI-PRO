package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Research-only fixed origin guard. No market parsing/risk/read scheduling
 * or readiness. An immutable origin envelope conservatively encloses each
 * later independently authenticated prior bound. If it no longer encloses
 * the actual reference, REVOKE rather than retime past evidence or seek
 * a favorable interval. Margin is explicitly predeclared by a study,
 * never optimized on observed market events. Actual long reference
 * stability is not proven by synthetic controls.
 */
final class NtsFixedSessionStudy {
    private final NtsTimeLedger ledger;
    private final String network,generation;
    private final long session;
    private final NtsTimeLedger.Point origin;
    private final NtsTimeLedger.Bounds fixed;
    private boolean revoked;
    private String cutoffDiagnostic="not evaluated";
    synchronized String cutoffDiagnostic(){return cutoffDiagnostic;}
    private Batch latest;
    private NtsFixedSessionStudy(NtsTimeLedger ledger,String network,String generation,long session,
            NtsTimeLedger.Point origin,NtsTimeLedger.Bounds fixed){
        this.ledger=ledger;this.network=network;this.generation=generation;this.session=session;this.origin=origin;this.fixed=fixed;
    }
    static NtsFixedSessionStudy open(NtsTimeLedger ledger,String network,String generation,long session,
            NtsTimeLedger.Point origin,NtsTimeLedger.Point now,long margin){
        if(ledger==null||network==null||network.isEmpty()||generation==null||!ledger.generationActive(generation,network)||session<=0L||origin==null||now==null||
            margin<0L||margin>100L||now.elapsed<origin.elapsed||now.elapsed-origin.elapsed>2000L)return null;
        // Choose only from the actual prior receipt at the opening instant.
        // No future/malformed receipt can be used, no market contents enter.
        NtsTimeLedger.Bounds prior=ledger.external(origin,now,network);
        if(prior==null)return null;
        NtsTimeLedger.Bounds fixed=new NtsTimeLedger.Bounds(prior.low-margin,prior.high+margin);
        if(!fixed.valid()||fixed.low<origin.wall-5000L||fixed.high>origin.wall+5000L)return null;
        return new NtsFixedSessionStudy(ledger,network,generation,session,origin,fixed);
    }
    static final class Batch {
        final long session;
        final NtsTimeLedger.Point origin,last;
        final NtsTimeLedger.Bounds fixed;
        private final Set<NtsTimeLedger.Point> points;
        private Batch(long session,NtsTimeLedger.Point origin,NtsTimeLedger.Bounds fixed,List<NtsTimeLedger.Point> points){
            this.session=session;this.origin=origin;this.last=points.get(points.size()-1);this.fixed=fixed;this.points=new HashSet<>(points);
        }
        // Only previously verified raw coordinates, no invented/future points.
        NtsTimeLedger.Bounds at(NtsTimeLedger.Point p){
            if(!points.contains(p))return null;
            long d=p.elapsed-origin.elapsed;
            return new NtsTimeLedger.Bounds(fixed.low+d,fixed.high+d);
        }
    }
    /** Exact raw outgoing/received REST timestamp check, no new event or
     * advance of the worker batch token. A reference escape is terminal. */
    synchronized NtsTimeLedger.Bounds external(long expected,String activeNetwork,NtsTimeLedger.Point point,NtsTimeLedger.Point now){
        if(revoked||expected!=session||!network.equals(activeNetwork)||!ledger.generationActive(generation,network)||
            point==null||point.elapsed<origin.elapsed||point.wall<origin.wall||
            Math.abs((point.wall-origin.wall)-(point.elapsed-origin.elapsed))>500L){
            cutoffDiagnostic="identity/raw fixed origin refusal; revoked="+revoked+" ledger="+ledger.reason();revoke();return null;}
        NtsTimeLedger.Bounds actual=ledger.external(point,now,network);
        long d=point.elapsed-origin.elapsed;
        if(actual==null||actual.low<fixed.low+d||actual.high>fixed.high+d){
            cutoffDiagnostic=actual==null?"external prior proof refused; ledger="+ledger.reason():
                "fixed enclosure escaped actual=["+actual.low+","+actual.high+"] fixed=["+(fixed.low+d)+","+(fixed.high+d)+"]";
            revoke();return null;}
        return new NtsTimeLedger.Bounds(fixed.low+d,fixed.high+d);
    }
    synchronized void revoke(){revoked=true;latest=null;}
    synchronized boolean currentBatch(Batch b,NtsTimeLedger.Point now,String activeNetwork){
        if(revoked||b==null||latest!=b)return false;
        if(now==null||!network.equals(activeNetwork)||!ledger.generationActive(generation,network)||
            now.elapsed<b.last.elapsed||now.elapsed-b.last.elapsed>2000L||now.wall<b.last.wall||
            now.wall-b.last.wall>2000L||Math.abs((now.wall-b.last.wall)-(now.elapsed-b.last.elapsed))>10L){
            revoke();return false;
        }
        NtsTimeLedger.Bounds live=ledger.current(now,network);
        long d=now.elapsed-origin.elapsed;
        if(live==null||live.low<fixed.low+d||live.high>fixed.high+d){revoke();return false;}
        // This is REFERENCE currency only; original exact worker ack, raw
        // network/lifecycle checks and second-phase deadlines remain required.
        return true;
    }
    long independentWidth(){return fixed.high-fixed.low;}
    synchronized boolean revoked(){return revoked;}
    synchronized Batch verify(long expected,String currentNetwork,List<NtsTimeLedger.Point> supplied,NtsTimeLedger.Point now){
        latest=null;
        if(revoked){cutoffDiagnostic="verify already revoked";return null;}
        if(!ledger.generationActive(generation,network)||expected!=session||!network.equals(currentNetwork)||supplied==null||supplied.isEmpty()||supplied.size()>8192||now==null){
            cutoffDiagnostic="verify identity/raw list refusal; ledger="+ledger.reason();revoked=true;return null;
        }
        // Defensive copy: the caller's mutable raw point list is not retained.
        List<NtsTimeLedger.Point> points=new ArrayList<>(supplied);
        NtsTimeLedger.Point last=null;
        for(NtsTimeLedger.Point p:points){
            if(p==null||p.wall<origin.wall||p.elapsed<origin.elapsed||
                Math.abs((p.wall-origin.wall)-(p.elapsed-origin.elapsed))>500L||
                last!=null&&(p.wall<last.wall||p.elapsed<last.elapsed)){
                cutoffDiagnostic="verify raw fixed origin/order refusal; point="+(p==null?"null":p.wall+":"+p.elapsed)+
                    " previous="+(last==null?"none":last.wall+":"+last.elapsed);revoked=true;return null;
            }
            last=p;
        }
        // Source ledger separately enforces <=95s bounded raw point span,
        // prior delivery order, actual current source freshness, strict
        // original raw continuity and source/network revocation.
        NtsTimeLedger.Hull own=ledger.capture(points,now,network);
        if(own==null){cutoffDiagnostic="verify ledger capture refusal; ledger="+ledger.reason();revoked=true;return null;}
        long d=own.origin.elapsed-origin.elapsed;
        if(own.bounds.low<fixed.low+d||own.bounds.high>fixed.high+d){
            cutoffDiagnostic="verify hull escape actual=["+own.bounds.low+","+own.bounds.high+"] fixed=["+(fixed.low+d)+","+(fixed.high+d)+"]";
            revoked=true;return null;
        }
        // Stronger whole-batch coordinate check; verified endpoints are
        // constant-origin exactly, so original elapsed pacing is retained.
        latest=new Batch(session,origin,fixed,points);return latest;
    }
}
