import expo.modules.btclocalanalysis.FormingVolumeStop;
import expo.modules.btclocalanalysis.LiveRecoveryWindow;

/** Synthetic native routing/quiet window tests. No network or admission. */
public final class HistoricalRecoveryCheck {
    static int total;
    static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);total++;}
    public static void main(String[] args){
        long open=1798374960000L, receipt=open+19000L;
        FormingVolumeStop stop=new FormingVolumeStop();
        stop.observe("1m",open,"0.7016",receipt-343,1);
        stop.observe("1m",open,"0.7014",receipt,2);
        var p=LiveRecoveryWindow.plan(false,false,true,false,10000,14,stop.failure(),stop.regression());
        check(p!=null&&p.historicalOnly(),"1m distinct history lane");
        check(p.firstRegression.affectedMinuteOpen()==open,"affected open");
        check(p.firstRegression.receivedWall()==receipt,"wall receipt");
        check(!p.historyWallAllowed(receipt+299999),"not quiet enough");
        check(p.historyWallAllowed(receipt+300000),"wall quiet bound");
        check(!p.historyWallAllowed(receipt-100),"wall backward");
        check(!p.take(309999,true,0,0),"monotonic too soon");
        check(!p.take(310000,true,0,0),"one-shot consumed");
        var good=LiveRecoveryWindow.plan(false,false,true,false,10000,14,stop.failure(),stop.regression());
        check(good.take(310000,true,0,0),"monotonic quiet");
        check(!good.take(310001,true,0,0),"no second fallback");
        check(LiveRecoveryWindow.plan(false,true,true,false,10000,14,stop.failure(),stop.regression())==null,"private profile blocked");
        FormingVolumeStop other=new FormingVolumeStop();
        long five=open-open%300000L;
        other.observe("5m",five,"10",receipt-343,1);
        other.observe("5m",five,"9",receipt,2);
        var prior=LiveRecoveryWindow.plan(false,false,true,false,10000,14,other.failure(),other.regression());
        check(prior!=null&&!prior.historicalOnly(),"other period keeps original live lane");
        check(!prior.historyWallAllowed(receipt+300000),"other period not historical");
        check(!LiveRecoveryWindow.plan(false,false,true,false,10000,14,"known old receipt").historicalOnly(),"missing exact regression cannot claim historical");
        System.out.println("Historical recovery native routing: "+total+" assertions passed.");
    }
}
