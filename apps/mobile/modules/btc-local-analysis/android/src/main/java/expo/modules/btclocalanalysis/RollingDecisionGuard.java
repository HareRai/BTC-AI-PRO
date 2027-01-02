package expo.modules.btclocalanalysis;

/** Independent native time checks in addition to the exact rolling receipt.
 * No allowance changes from original quote freshness or current-minute gate. */
final class RollingDecisionGuard{
    static boolean current(RollingFrameBuffer.Batch b,long nowWall,long nowElapsed,long at,long marketTime,long deadline){
        return b!=null&&at>=b.wall&&at<=nowWall&&nowWall-b.wall<=RollingFrameBuffer.HANDOFF_MS&&
            nowElapsed>=b.elapsed&&nowElapsed-b.elapsed<=RollingFrameBuffer.HANDOFF_MS&&nowElapsed<=deadline&&
            Math.abs((nowWall-b.wall)-(nowElapsed-b.elapsed))<=500L&&marketTime>0&&marketTime<=at&&
            nowWall-marketTime<=10000L&&Math.floorDiv(b.wall,60000L)==Math.floorDiv(nowWall,60000L);
    }
    private RollingDecisionGuard(){}
}
