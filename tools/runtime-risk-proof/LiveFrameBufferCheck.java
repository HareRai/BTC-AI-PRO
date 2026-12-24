import expo.modules.btclocalanalysis.LiveFrameBuffer;
public final class LiveFrameBufferCheck {
    static final long WALL=1796083237000L,ELAPSED=100000L;
    static void require(boolean b){if(!b)throw new AssertionError();}
    public static void main(String[] args){
        LiveFrameBuffer b=new LiveFrameBuffer();
        long s=b.begin(WALL,ELAPSED);
        require(b.append(s,WALL+1,ELAPSED+1,"Ping"));
        require(b.append(s,WALL+2,ELAPSED+2,"{}"));
        LiveFrameBuffer.Snapshot a=b.snapshot(s,WALL+3,ELAPSED+3);
        require(a!=null&&a.frames.size()==2&&a.frames.get(0).raw.equals("Ping"));
        try{a.frames.clear();throw new AssertionError();}catch(UnsupportedOperationException expected){}
        require(b.append(s,WALL+4,ELAPSED+4,"new")&&a.frames.size()==2);
        b.invalidate(s);require(b.snapshot(s,WALL+5,ELAPSED+5)==null);
        long next=b.begin(WALL,ELAPSED);
        require(!b.append(s,WALL+1,ELAPSED+1,"old")&&b.snapshot(next,WALL+1,ELAPSED+1).frames.isEmpty());
        require(!b.append(next,WALL+1000,ELAPSED+2,"clock jump"));
        require(b.snapshot(next,WALL+2,ELAPSED+2)==null);
        s=b.begin(WALL,ELAPSED);require(b.append(s,WALL+2,ELAPSED+2,"a"));
        require(!b.append(s,WALL+1,ELAPSED+1,"out of order"));
        s=b.begin(WALL,ELAPSED);require(b.snapshot(s,WALL+95000,ELAPSED+95000)==null);
        s=b.begin(WALL,ELAPSED);require(!b.append(s,WALL+1,ELAPSED+1,"x".repeat(1048577)));
        s=b.begin(WALL,ELAPSED);
        for(int i=0;i<4096;i++)require(b.append(s,WALL+i,ELAPSED+i,"{}"));
        require(!b.append(s,WALL+4096,ELAPSED+4096,"{}"));
        s=b.begin(WALL,ELAPSED);
        String big="x".repeat(1048576);
        for(int i=0;i<8;i++)require(b.append(s,WALL+i,ELAPSED+i,big));
        require(!b.append(s,WALL+8,ELAPSED+8,"x"));
        // Timing hints only; the raw-frame replay is still the admission
        // authority. Test exact gate and minute/deadline boundaries.
        require(LiveFrameBuffer.freshTradeHint(WALL,WALL));
        require(LiveFrameBuffer.freshTradeHint(WALL,WALL-10000));
        require(!LiveFrameBuffer.freshTradeHint(WALL,WALL-10001));
        require(!LiveFrameBuffer.freshTradeHint(WALL,WALL+1));
        require(!LiveFrameBuffer.freshTradeHint(WALL,0));
        long minute=WALL-Math.floorMod(WALL,60000L);
        require(LiveFrameBuffer.freshWaitSlice(minute+1000,ELAPSED,ELAPSED+3000,minute)==100);
        require(LiveFrameBuffer.freshWaitSlice(minute+59899,ELAPSED,ELAPSED+3000,minute)==1);
        require(LiveFrameBuffer.freshWaitSlice(minute+59900,ELAPSED,ELAPSED+3000,minute)==0);
        require(LiveFrameBuffer.freshWaitSlice(minute+60000,ELAPSED,ELAPSED+3000,minute)==0);
        require(LiveFrameBuffer.freshWaitSlice(minute-1,ELAPSED,ELAPSED+3000,minute)==0);
        require(LiveFrameBuffer.freshWaitSlice(minute+1000,ELAPSED,ELAPSED+1,minute)==1);
        require(LiveFrameBuffer.freshWaitSlice(minute+1000,ELAPSED,ELAPSED,minute)==0);
        require(LiveFrameBuffer.freshWaitSlice(minute+1000,ELAPSED,ELAPSED+3000,0)==0);
        System.out.println("Capture hint: exact freshness/future boundary and bounded wait before minute/deadline passed.");
        System.out.println("Native buffer: order, snapshot copy, old-session rejection, disconnect, clock shift, deadline, frame size/count and aggregate size guards passed.");
    }
}
