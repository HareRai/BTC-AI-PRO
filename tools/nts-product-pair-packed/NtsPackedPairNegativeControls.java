package expo.modules.btclocalanalysis;
import android.app.Activity;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.SystemClock;
import java.util.Collections;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** Disposable actual Android packed private-worker negative controls. No
 * market or real profile. Synthetic fence/coordinates cannot authorize any
 * original positive candidate here; no injected private pair in the Worker. */
public final class NtsPackedPairNegativeControls {
    private static void need(boolean b,String code){if(!b)throw new IllegalStateException(code);}
    private static long deadline(long delta){return SystemClock.elapsedRealtime()+delta;}
    private static final class Owner {
        final NtsProductEpochFenceResearch fence=new NtsProductEpochFenceResearch();
        final Object owner=new Object(),source=new Object(),socket=new Object();
        final NtsProductEpochFenceResearch.Epoch epoch=fence.begin(owner,3,1,7,true);
        final NtsProductEpochFenceResearch.Current current;
        Owner(NtsProductWorkerChannelResearch worker){
            need(fence.bind(epoch,source,socket,worker),"synthetic owner fence");
            current=fence.record(epoch,1,new Object(),new Object(),new Object(),true);need(current!=null,"synthetic current");
        }
    }
    private static void empty(LocalStrategyJournal j){
        SQLiteDatabase db=j.getReadableDatabase();
        for(String table:LocalStrategyJournal.TABLES)try(Cursor c=db.rawQuery("SELECT count(*) FROM "+table,null)){
            need(c.moveToFirst()&&c.getLong(0)==0,"private negative changed table");
        }
        try(Cursor c=db.rawQuery("PRAGMA integrity_check",null)){need(c.moveToFirst()&&"ok".equals(c.getString(0)),"integrity");}
        try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)){need(!c.moveToFirst(),"foreign keys");}
    }
    public static boolean run(Activity app,String profile)throws Exception{
        need("com.btcaipro.app.productportresearch".equals(app.getPackageName()),"disposable package only");
        String name="btc-local-selftest-"+UUID.randomUUID().toString().replace("-","")+".db";
        LocalStrategyJournal j=LocalStrategyJournal.isolatedSynthetic(app,name);
        NtsProductWorkerChannelResearch c=null;AtomicBoolean active=new AtomicBoolean(true);
        try{
            empty(j);c=NtsProductWorkerChannelResearch.open(app,active::get,deadline(10000L));
            need(Boolean.TRUE.equals(c.call("warm","",0,0,deadline(90000L)).getJSONObject("result").opt("warm")),"actual private worker warm");
            need(Boolean.TRUE.equals(c.call("configure_explicit",profile,7,3,deadline(10000L)).getJSONObject("result").opt("profile_accepted")),"explicit synthetic profile");
            boolean general=false;
            try{c.call("take_native_pair","{}",7,3,deadline(1000L));}catch(IllegalStateException expected){general=true;}
            need(general&&!c.observedPrivatePairRefusal(),"general raw pair route must never dispatch");
            Owner o=new Owner(c);AtomicInteger checks=new AtomicInteger();
            NtsPrivatePairAdapterResearch.Stamp observed=new NtsPrivatePairAdapterResearch.Stamp(1798790000000L,1798790000005L);
            NtsDualRollbackCoordinatorResearch.Verdict v=c.takeAndRehearse(21L,1L,7,3,deadline(10000L),profile,o.fence,o.current,
                Collections.singleton(observed),observed,()->{checks.incrementAndGet();return true;},j);
            need(v==NtsDualRollbackCoordinatorResearch.Verdict.STALE&&checks.get()>0&&c.observedPrivatePairRefusal(),"actual early original worker refusal not received");
            need(c.closeAndAwait(deadline(5000L)),"native pair teardown");c=null;empty(j);
            c=NtsProductWorkerChannelResearch.open(app,active::get,deadline(10000L));Owner stale=new Owner(c);
            v=c.takeAndRehearse(21L,1L,7,3,deadline(1000L),profile,stale.fence,stale.current,Collections.singleton(observed),observed,()->false,j);
            need(v==NtsDualRollbackCoordinatorResearch.Verdict.STALE&&!c.observedPrivatePairRefusal(),"stale native source must refuse before dispatch");
            need(c.closeAndAwait(deadline(5000L)),"stale owner teardown");c=null;empty(j);return true;
        }finally{
            if(c!=null)c.closeAndAwait(deadline(5000L));j.close();need(app.deleteDatabase(name),"isolated journal cleanup");
        }
    }
}
