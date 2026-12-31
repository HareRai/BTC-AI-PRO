package expo.modules.btclocalanalysis;
public final class NtsReceiptMathCheck {
    static void check(boolean b,String why){if(!b)throw new AssertionError(why);}
    public static void main(String[] args){
        // Original sanitized public NTS receipt from actual disposable app CI;
        // these offline assertions only re-evaluate its arithmetic.
        var r=new NtsReceiptMath.WireReceipt("a16fc138b729332d7fb2e3b37e0f885c","657c74f11032f5a362bae7d09ac6d979ec4229bc91915116bdf8b00b88cc935b","100:wlan0","time.cloudflare.com","162.159.200.1:123","240300e6000006d7000000290af90804eee12ea394f9d43de17482889bf87b15eee12eca392dbd77eee12eca3934d74c",true,true,false,false,4,3,0,150301010L,153614943L,137275244204L,137278558998L,1798746185770210431L,1798746185773524424L,1798746185770327846L,1798746186223354188L,1798746186223462540L,1798746185773438365L,1798746147581937089L,26718140L,625610L,14L,3002167L);
        var sample=NtsReceiptMath.derive(r,r.w1/1000000L+450L,r.b1/1000000L,r.w1/1000000L);
        check(sample!=null,"actual authenticated receipt arithmetic");
        check(sample.bounds.high-sample.bounds.low<=300,"outward width");
        check(sample.bounds.low<sample.osTime&&sample.bounds.high>sample.osTime,"actual OS time contained in this receipt");
        var bad=new NtsReceiptMath.WireReceipt(r.gen,r.uid,r.network,r.source,r.destination,r.header,false,true,false,false,r.version,r.stratum,r.leap,r.m0,r.m1,r.b0,r.b1,r.w0,r.w1,r.t1,r.t2,r.t3,r.t4,r.reference,r.rootDelay,r.dispersion,r.precision,r.rtt);
        check(NtsReceiptMath.derive(bad,sample.osTime,sample.osElapsed,sample.osWall)==null,"unauthenticated receipt refused");
        var mismatch=new NtsReceiptMath.WireReceipt(r.gen,r.uid,r.network,r.source,r.destination,r.header,true,true,false,false,r.version,r.stratum,r.leap,r.m0,r.m1,r.b0,r.b1,r.w0,r.w1,r.t1,r.t2+1_000_000L,r.t3,r.t4,r.reference,r.rootDelay,r.dispersion,r.precision,r.rtt);
        check(NtsReceiptMath.derive(mismatch,sample.osTime,sample.osElapsed,sample.osWall)==null,"header/time mismatch refused");
        System.out.println("Actual archived native time receipt arithmetic and rejection controls passed; not runtime admission.");
    }
}
