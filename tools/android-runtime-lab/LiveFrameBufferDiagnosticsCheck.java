package expo.modules.btclocalanalysis;

/** Native buffer failure evidence only, no market data and no relaxed limits. */
public final class LiveFrameBufferDiagnosticsCheck {
    private static final long WALL=1798374480000L;
    private static int checks;
    private static void check(boolean yes,String name){
        if(!yes)throw new AssertionError(name);checks++;
    }
    public static void main(String[] args){
        LiveFrameBuffer b=new LiveFrameBuffer();
        long id=b.begin(WALL,0);
        for(int i=0;i<4096;i++)if(!b.append(id,WALL+i,i,"x"))throw new AssertionError("valid original count");
        check(!b.append(id,WALL+4096,4096,"x"),"exact original frame-count boundary");
        String receipt=b.rejectionReceipt();
        check(receipt.equals("FRAME_COUNT:frames=4096:bytes=4096"),"pre-clear exact counts");
        check(b.snapshot(id,WALL+4096,4096)==null,"rejection clears admission evidence");
        b.invalidate(id);
        check(receipt.equals(b.rejectionReceipt()),"cleanup cannot erase first failure");
        long next=b.begin(WALL,0);
        check(b.rejectionReceipt().equals("none"),"new session resets diagnostics");
        String full="x".repeat(1048576);
        for(int i=0;i<8;i++)if(!b.append(next,WALL+i,i,full))throw new AssertionError("valid original bytes");
        check(!b.append(next,WALL+8,8,"x")&&b.rejectionReceipt().equals("BYTE_COUNT:frames=8:bytes=8388608"),"exact 8MiB budget");
        next=b.begin(WALL,0);
        check(!b.append(next,WALL,0,full+"x")&&b.rejectionReceipt().startsWith("FRAME_LENGTH:"),"exact character limit");
        next=b.begin(WALL,0);
        check(!b.append(next,WALL,0,"中".repeat(400000))&&b.rejectionReceipt().startsWith("FRAME_BYTES:"),"UTF8 byte limit");
        next=b.begin(WALL,0);
        check(!b.append(next,WALL,0,null)&&b.rejectionReceipt().startsWith("MISSING_RAW:"),"null raw");
        next=b.begin(WALL,0);
        check(b.append(next,WALL+94999,94999,"x"),"last allowed elapsed ms");
        check(!b.append(next,WALL+95000,95000,"x")&&b.rejectionReceipt().startsWith("DURATION:"),"no time extension");
        next=b.begin(WALL,0);
        check(b.append(next,WALL+501,1,"x"),"unchanged 500ms inclusive divergence");
        check(b.snapshot(next,WALL+503,2)==null&&b.rejectionReceipt().startsWith("CLOCK_DIVERGENCE:"),"501ms denied on snapshot");
        next=b.begin(WALL,0);
        check(!b.append(next,WALL-1,0,"x")&&b.rejectionReceipt().startsWith("WALL_ORDER:"),"backward wall denied");
        next=b.begin(WALL,0);
        check(b.append(next,WALL+5,5,"x"),"valid first frame");
        check(!b.append(next,WALL+4,4,"x")&&b.rejectionReceipt().startsWith("ELAPSED_ORDER:"),"backward monotonic denied");
        next=b.begin(WALL,0);
        check(!b.append(next-1,WALL,0,"x")&&b.rejectionReceipt().equals("none"),"wrong session cannot poison active evidence");
        check(b.append(next,WALL,0,"x")&&b.snapshot(next,WALL,0)!=null,"current session unaffected");
        System.out.println("Live frame termination diagnostics: "+checks+" synthetic checks passed; original limits unchanged.");
    }
}
