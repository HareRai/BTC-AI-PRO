package expo.modules.btclocalanalysis;

/** Native-only handoff guard for private rollback rehearsal; no publication. */
public final class DecisionSessionGuard {
    private DecisionSessionGuard(){}
    /** Any new frame is conservatively a revision until native original-parser parity exists. */
    public static boolean current(LiveFrameBuffer.Snapshot selected,LiveFrameBuffer.Snapshot now,
                                  long marketTime,long decisionTime) {
        if(selected==null||now==null||selected.frames.isEmpty()||
            selected.session!=now.session||selected.startWall!=now.startWall||
            selected.startElapsed!=now.startElapsed||selected.wall!=decisionTime||
            now.wall<decisionTime||now.elapsed<selected.elapsed||
            now.elapsed-selected.elapsed>2000||now.wall-decisionTime>2000||
            marketTime<=0||marketTime>decisionTime||marketTime>now.wall||
            now.wall-marketTime>10000||
            Math.floorDiv(now.wall,60000L)!=Math.floorDiv(decisionTime,60000L)||
            now.frames.size()!=selected.frames.size())return false;
        // The buffer captures immutable Frame references and never swaps older
        // frames while the connection stays active. Compare all references.
        for(int i=0;i<now.frames.size();i++)if(now.frames.get(i)!=selected.frames.get(i))return false;
        return true;
    }
}
