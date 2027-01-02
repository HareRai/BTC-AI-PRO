package expo.modules.btclocalanalysis;
import java.util.ArrayList;
import java.util.List;

public final class RestClockLedgerCheck {
    static final long W=1798446600000L,M=100000L;
    static final String[] names={"1w","1w","1d","1d","4h","4h","1h","1h","30m","30m","15m","15m","5m","5m","contracts","premiumIndex","fundingRate","1m","1m"};
    static int n;
    static void yes(boolean b){if(!b)throw new AssertionError("check "+(n+1));n++;}
    static List<RestClockLedger.Entry> batch(long shift){
        List<RestClockLedger.Entry> out=new ArrayList<>();
        for(int i=0;i<19;i++){long t=4000L+i*3500L;out.add(new RestClockLedger.Entry(names[i],W+t+shift,W+t+shift+200,M+t,M+t+200));}
        return out;
    }
    static RestClockLedger.Result audit(List<RestClockLedger.Entry> e,long shift,int attempts){
        return RestClockLedger.audit(W+shift,M,W+shift+71000,M+71000,attempts,e);
    }
    static void reject(List<RestClockLedger.Entry> e,int i,RestClockLedger.Entry value){
        e.set(i,value);yes(audit(e,0,19).verified==i);
    }
    public static void main(String[] args){
        for(long shift:new long[]{-1023,-950,-855,0,855,1023})
            yes(audit(batch(shift),shift,19).verified==19);
        yes(audit(batch(0),0,19).receipt().contains("不改变实时准入"));
        yes(audit(batch(0),0,20).verified==0);yes(audit(batch(0),0,18).verified==0);
        yes(audit(null,0,19).verified==0);
        List<RestClockLedger.Entry> l=batch(0);l.remove(18);yes(audit(l,0,19).verified==0);
        l=batch(0);l.add(l.get(18));yes(audit(l,0,19).verified==0);
        for(int i=0;i<19;i++){List<RestClockLedger.Entry> a=batch(0);RestClockLedger.Entry e=a.get(i);
            reject(a,i,new RestClockLedger.Entry(e.label,e.requested,e.received,null,e.receivedElapsed));
            a=batch(0);reject(a,i,new RestClockLedger.Entry(e.label,e.requested,e.received,e.requestedElapsed,"100000"));
            a=batch(0);reject(a,i,new RestClockLedger.Entry(e.label,e.requested,e.received,e.requestedElapsed,Double.valueOf(1)));
            a=batch(0);reject(a,i,new RestClockLedger.Entry("wrong",e.requested,e.received,e.requestedElapsed,e.receivedElapsed));
        }
        l=batch(0);RestClockLedger.Entry e=l.get(1);
        reject(l,1,new RestClockLedger.Entry(e.label,e.requested,e.received, M+4000,M+4200));
        l=batch(0);e=l.get(1);reject(l,1,new RestClockLedger.Entry(e.label,(Long)e.requested-1,(Long)e.received-1,(Long)e.requestedElapsed-1,(Long)e.receivedElapsed-1));
        l=batch(0);e=l.get(7);reject(l,7,new RestClockLedger.Entry(e.label,(Long)e.requested+11,(Long)e.received+11,e.requestedElapsed,e.receivedElapsed));
        l=batch(0);e=l.get(10);reject(l,10,new RestClockLedger.Entry(e.label,e.requested,(Long)e.received+6,e.requestedElapsed,e.receivedElapsed));
        l=batch(0);e=l.get(18);reject(l,18,new RestClockLedger.Entry(e.label,e.requested,W+72000,e.requestedElapsed,M+72000));
        l=batch(0);e=l.get(0);reject(l,0,new RestClockLedger.Entry(e.label,W-1,W+1,M-1,M+1));
        yes(RestClockLedger.audit(W,M,W+71011,M+71000,19,batch(0)).verified==0);
        yes(RestClockLedger.audit(W,M,W+95000,M+95000,19,batch(0)).verified==0);
        yes(RestClockLedger.audit(Long.MAX_VALUE,M,Long.MAX_VALUE,M+1,19,batch(0)).verified==0);
        System.out.println("REST clock ledger "+n+" checks passed (synthetic, display only)");
    }
}
