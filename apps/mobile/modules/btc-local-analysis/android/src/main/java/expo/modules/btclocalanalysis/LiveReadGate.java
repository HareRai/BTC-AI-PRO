package expo.modules.btclocalanalysis;

/**
 * Conservative native pre-read clock gate. Uses the actual socket-open and
 * received-frame wall/elapsed clocks, not the initial button or REST timer.
 * The independent Python raw replay remains authoritative and is unchanged.
 */
public final class LiveReadGate {
    private final long startWall,startElapsed;
    private long lastWall,lastElapsed,heartbeatWall;
    private boolean acknowledged,ping;
    private String failure;
    public LiveReadGate(long wall,long elapsed){
        startWall=lastWall=wall;startElapsed=lastElapsed=elapsed;
    }
    /** Check BEFORE accepting a frame or starting another REST request. */
    public boolean check(long wall,long elapsed){
        if(failure!=null)return false;
        if(wall<lastWall||elapsed<lastElapsed||
            Math.abs((wall-startWall)-(elapsed-startElapsed))>500L){
            failure="实时会话时钟异常";return false;
        }
        lastWall=wall;lastElapsed=elapsed;
        if(!acknowledged&&wall-startWall>20000L){
            failure="订阅确认超过20秒，停止读取行情";return false;
        }
        if(wall-(ping?heartbeatWall:startWall)>25000L){
            failure="距上次心跳超过25秒，停止读取行情";return false;
        }
        return true;
    }
    // Called only after the actual raw frame was received and check passed.
    public void acknowledge(){if(failure==null)acknowledged=true;}
    public void heartbeat(){if(failure==null){ping=true;heartbeatWall=lastWall;}}
    public boolean ready(long wall,long elapsed){return check(wall,elapsed)&&acknowledged&&ping;}
    public String failure(){return failure;}
}
