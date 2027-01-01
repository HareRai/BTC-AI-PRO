package expo.modules.btclocalanalysis;
import java.util.function.BooleanSupplier;

/** Testable sequencing only, not a SQLite implementation or publication.
 * Actual port must call LocalStrategyJournal.rehearseCurrent (false-commit
 * original path) for BOTH exact payloads, with original limits/at values.
 * A failure cannot become a positive. No ticket or candidate leaves this
 * coordinator, and actual native proof is freshly evaluated at each check. */
final class NtsDualRollbackCoordinatorResearch {
    enum Verdict { MATCHED_REHEARSAL, WITHHELD, STALE }
    enum Outcome { ACCEPTED, DENIED, STALE }
    interface RollbackOnly { Outcome rehearse(BooleanSupplier originalCurrent)throws Exception; }
    static Verdict run(NtsProductEpochFenceResearch fence,NtsProductEpochFenceResearch.Current current,
                       BooleanSupplier actualNativeFresh,RollbackOnly lower,RollbackOnly upper){
        if(fence==null||current==null||actualNativeFresh==null||lower==null||upper==null||lower==upper)return Verdict.STALE;
        BooleanSupplier active=()->fence.guard(current,actualNativeFresh);
        try{
            if(!active.getAsBoolean())return Verdict.STALE;
            Outcome a=lower.rehearse(active);
            if(a==null||a==Outcome.STALE||!active.getAsBoolean())return Verdict.STALE;
            // Both original dry-run transactions must be performed, using
            // the separate proof-clock coordinates, without either commit.
            Outcome b=upper.rehearse(active);
            if(b==null||b==Outcome.STALE||!active.getAsBoolean())return Verdict.STALE;
            return a==Outcome.ACCEPTED&&b==Outcome.ACCEPTED?Verdict.MATCHED_REHEARSAL:Verdict.WITHHELD;
        }catch(Exception e){return Verdict.STALE;}
    }
}
