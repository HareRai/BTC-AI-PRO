package expo.modules.btclocalanalysis;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
/** Minimal offline self-instrumenting disposable APK, no application UI,
 * INTERNET permission, user account, market, strategy publishing or real DB. */
public final class NtsDualJournalInstrumentation extends Instrumentation {
    @Override public void onCreate(Bundle arguments){super.onCreate(arguments);start();}
    @Override public void onStart(){
        Bundle result=new Bundle();
        try{
            Context context=getTargetContext();
            if(!"org.btcaipro.dualjournalresearch".equals(context.getPackageName()))
                throw new IllegalStateException("not disposable isolated package");
            String marker=NtsDualRollbackSqliteResearch.run(context);
            if(!"SYNTHETIC_DUAL_SQLITE_PASS races=12 both_rollback=true one_denial=true tables_empty=true publish=false".equals(marker))
                throw new IllegalStateException("unexpected return");
            result.putString("stream","\n"+marker+"\n");finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nSYNTHETIC_DUAL_SQLITE_REFUSED "+e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage())+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
