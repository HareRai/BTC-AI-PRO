package expo.modules.btclocalanalysis;

public final class RollingFrameBufferCheck {
    private static final long WALL=1766649602000L,MONO=100000L;
    private static int passed;
    static void require(boolean condition,String label){
        if(!condition)throw new AssertionError(label);
        passed++;System.out.println("PASS "+label);
    }
    static LiveFrameBuffer.Snapshot snap(LiveFrameBuffer original,long id,long t){
        return original.snapshot(id,WALL+t,MONO+t);
    }
    static RollingFrameBuffer fresh(){
        LiveFrameBuffer original=new LiveFrameBuffer();
        long id=original.begin(WALL,MONO);
        original.append(id,WALL+1000L,MONO+1000L,"a");
        var initial=snap(original,id,70000L);
        original.append(id,WALL+71000L,MONO+71000L,"b");
        var current=snap(original,id,72000L);
        RollingFrameBuffer roll=new RollingFrameBuffer();
        if(!roll.activate(initial,current,MONO+95000L))throw new AssertionError("fixture");
        return roll;
    }
    public static void main(String[] args){
        RollingFrameBuffer roll=fresh();
        var a=roll.checkpoint(1,WALL+73000L,MONO+73000L);
        require(a.first==1&&a.next()==2&&a.frames.get(0).raw.equals("b"),"initial suffix preserved");
        require(roll.checkpoint(1,WALL+73100L,MONO+73100L)==null,"one in-flight batch");
        require(roll.append(1,WALL+73500L,MONO+73500L,"c"),"later frame queued before ACK");
        var ack=roll.acknowledge(a,2,WALL+73600L,MONO+73600L);
        require(ack.accepted&&!ack.caughtUp,"ack cannot erase later frame");
        var b=roll.checkpoint(1,WALL+74000L,MONO+74000L);
        require(b.first==2&&b.next()==3&&b.frames.get(0).raw.equals("c"),"contiguous suffix");
        ack=roll.acknowledge(b,3,WALL+74100L,MONO+74100L);
        require(ack.accepted&&ack.caughtUp,"exact caught-up receipt");
        require(roll.append(1,WALL+90000L,MONO+90000L,"d"),"continue live to 90s");
        var c=roll.checkpoint(1,WALL+91000L,MONO+91000L);
        require(roll.acknowledge(c,4,WALL+91100L,MONO+91100L).accepted,"checkpoint 91s");
        require(roll.append(1,WALL+110000L,MONO+110000L,"e"),"continue after original 95s");
        var d=roll.checkpoint(1,WALL+111000L,MONO+111000L);
        require(roll.acknowledge(d,5,WALL+111100L,MONO+111100L).accepted,"rolling receipt 111s");

        roll=fresh();a=roll.checkpoint(1,WALL+73000L,MONO+73000L);
        require(!roll.acknowledge(a,a.next()+1,WALL+73500L,MONO+73500L).accepted&&!roll.active(),"wrong sequence closes");
        roll=fresh();a=roll.checkpoint(1,WALL+73000L,MONO+73000L);
        require(!roll.acknowledge(a,a.next(),WALL+75001L,MONO+75001L).accepted,"expired handoff");
        roll=fresh();a=roll.checkpoint(1,WALL+73000L,MONO+73000L);
        require(!roll.checkAlive(1,WALL+75001L,MONO+75001L)&&!roll.active(),"watchdog closes stalled worker without new frames");
        roll=fresh();a=roll.checkpoint(1,WALL+73000L,MONO+73000L);
        require(roll.acknowledge(a,a.next(),WALL+73100L,MONO+73100L).accepted,"valid one-use ACK");
        require(!roll.acknowledge(a,a.next(),WALL+73200L,MONO+73200L).accepted,"replayed ACK closes");
        roll=fresh();
        require(!roll.append(2,WALL+73000L,MONO+73000L,"x"),"wrong connection invalidates");
        roll=fresh();
        require(!roll.append(1,WALL+73000L,MONO+73501L,"x"),"clock shift invalidates");
        roll=fresh();
        require(!roll.append(1,WALL+71000L,MONO+71000L,"x"),"out of order receipt invalidates");
        roll=fresh();
        require(roll.checkpoint(1,WALL+95001L,MONO+95001L)==null&&!roll.active(),"checkpoint gap invalidates");
        roll=fresh();
        require(!roll.append(1,WALL+73000L,MONO+73000L,"x".repeat(1048577)),"oversize single frame");
        roll=fresh();
        for(int i=0;i<4095;i++)
            if(!roll.append(1,WALL+73000L,MONO+73000L,"x"))throw new AssertionError("pending cap");
        require(!roll.append(1,WALL+73000L,MONO+73000L,"x"),"bounded unacknowledged frame count");
        roll=fresh();
        for(int i=0;i<7;i++)
            if(!roll.append(1,WALL+73000L,MONO+73000L,"x".repeat(1048576)))throw new AssertionError("byte cap");
        require(!roll.append(1,WALL+73000L,MONO+73000L,"x".repeat(1048576)),"bounded unacknowledged bytes");

        LiveFrameBuffer original=new LiveFrameBuffer();
        long id=original.begin(WALL,MONO);
        original.append(id,WALL+1000,MONO+1000,"a");
        var initial=snap(original,id,70000);
        var current=snap(original,id,94000);
        roll=new RollingFrameBuffer();
        require(!roll.activate(initial,current,MONO+94000),"cannot extend original attempt deadline");
        require(snap(original,id,95000)==null,"original 95s capture remains unchanged");
        LiveFrameBuffer other=new LiveFrameBuffer();
        other.begin(WALL,MONO);other.append(1,WALL+1000,MONO+1000,"a");
        roll=new RollingFrameBuffer();
        require(!roll.activate(initial,snap(other,1,72000),MONO+95000),"different instance same numeric session rejected");
        roll=fresh();roll.invalidate();
        require(!roll.active()&&roll.checkpoint(1,WALL+73000,MONO+73000)==null,"explicit cancellation clears");
        System.out.println("rolling transport checks: "+passed);
    }
}
