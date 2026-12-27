import expo.modules.btclocalanalysis.LiveFrameBuffer;

/** Synthetic regression: a capture must bind actual time to the trade hint
 * and immutable frame selection. It is not market admission evidence. */
public final class FreshCaptureCheck {
    static final long BASE=1798374480000L;
    static void verify(boolean ok,String label){if(!ok)throw new AssertionError(label);}
    public static void main(String[] args){
        LiveFrameBuffer b=new LiveFrameBuffer();
        long id=b.begin(BASE,0);
        verify(b.append(id,BASE+100,100,"trade A"),"first frame");
        verify(LiveFrameBuffer.freshTradeHint(BASE+100,BASE+90),"old hint looked ready");
        verify(b.append(id,BASE+200,200,"trade B"),"a new frame arrives");
        long t=BASE+884; // latest trade 684ms ahead at the snapshot instant
        verify(b.snapshotIfFresh(id,BASE+200,200,t)==null,"new future trade rejected without truncating");
        var frozen=b.snapshot(id,BASE+200,200);
        verify(frozen.frames.size()==2&&frozen.wall==BASE+200,"diagnostic preserves both and actual clock");
        verify(b.snapshotIfFresh(id,BASE+883,883,t)==null,"one millisecond future");
        var valid=b.snapshotIfFresh(id,BASE+884,884,t);
        verify(valid!=null&&valid.frames.size()==2&&valid.wall==t&&valid.elapsed==884,"exact nonfuture bound");
        verify(b.append(id,BASE+900,900,"trade C"),"later frame");
        verify(valid.frames.size()==2&&valid.frames.get(1).raw.equals("trade B"),"capture is immutable");
        verify(b.snapshotIfFresh(id,BASE+10884,10884,t)!=null,"inclusive freshness");
        verify(b.snapshotIfFresh(id,BASE+10885,10885,t)==null,"expired quote rejected");
        verify(b.snapshotIfFresh(id+1,BASE+1000,1000,BASE+999)==null,"wrong generation");
        b.invalidate(id);
        verify(b.snapshotIfFresh(id,BASE+1000,1000,BASE+999)==null,"closed session");
        long next=b.begin(BASE+30000,30000);
        verify(b.snapshotIfFresh(id,BASE+30001,30001,BASE+30000)==null,"old generation cannot transfer");
        verify(b.snapshotIfFresh(next,BASE+30001,30001,0)==null,"no quote hint");
        verify(b.snapshotIfFresh(next,BASE+30502,30001,BASE+30000)==null,"unstable local clock still invalid");
        System.out.println("Fresh capture: 15 assertions passed (synthetic); original quote gates unchanged.");
    }
}
