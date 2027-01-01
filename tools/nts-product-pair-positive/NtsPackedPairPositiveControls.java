package expo.modules.btclocalanalysis;
import android.app.Activity;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.SystemClock;
import java.util.Collections;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.json.*;

/** Disposable actual Android WASM/private MessagePort/SQLite transport test.
 * ALL fixture economics and source/current/callback are explicitly synthetic.
 * Original user runtime never contains this test Worker or fixture path. */
public final class NtsPackedPairPositiveControls {
    private static void need(boolean b,String code){if(!b)throw new IllegalStateException(code);}
    private static long deadline(long delta){return SystemClock.elapsedRealtime()+delta;}
    private static final String PROFILE="{\"capital\":\"15000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private static final class Owner {
        final NtsProductEpochFenceResearch fence=new NtsProductEpochFenceResearch();
        final Object owner=new Object(),source=new Object(),socket=new Object();
        final NtsProductEpochFenceResearch.Epoch epoch=fence.begin(owner,3,1,7,true);
        final NtsProductEpochFenceResearch.Current current;
        Owner(NtsProductWorkerChannelResearch worker){need(fence.bind(epoch,source,socket,worker),"synthetic owner");current=fence.record(epoch,1,new Object(),new Object(),new Object(),true);need(current!=null,"synthetic current");}
    }
    private static JSONObject fixture(Activity app)throws Exception{
        ByteArrayOutputStream out=new ByteArrayOutputStream();try(InputStream in=app.getAssets().open(NativeJournalSelfTest.ASSET)){
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){need(out.size()+n<=524288,"fixture cap");out.write(b,0,n);}
        }
        byte[] raw=out.toByteArray();StringBuilder h=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(raw))h.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
        need(NativeJournalSelfTest.SHA.equals(h.toString()),"exact original synthetic fixture");JSONObject root=new JSONObject(new String(raw,StandardCharsets.UTF_8));
        need("SYNTHETIC_TEST_ONLY_NEVER_TRADE".equals(root.getString("kind"))&&root.getJSONArray("cases").length()==12,"fixture scope");return root.getJSONArray("cases").getJSONObject(0);
    }
    private static void empty(LocalStrategyJournal j){
        SQLiteDatabase db=j.getReadableDatabase();for(String table:LocalStrategyJournal.TABLES)try(Cursor c=db.rawQuery("SELECT count(*) FROM "+table,null)){need(c.moveToFirst()&&c.getLong(0)==0,"journal changed");}
        try(Cursor c=db.rawQuery("PRAGMA integrity_check",null)){need(c.moveToFirst()&&"ok".equals(c.getString(0)),"integrity");}
        try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)){need(!c.moveToFirst(),"foreign keys");}
    }
    public static boolean run(Activity app)throws Exception{
        need("com.btcaipro.app.productpairpositive".equals(app.getPackageName()),"disposable synthetic positive package only");
        JSONObject fixture=fixture(app);long at=fixture.getLong("at"),checked=fixture.getJSONObject("ticket").getJSONObject("contract").getLong("checked");
        NtsPrivatePairAdapterResearch.Stamp observed=new NtsPrivatePairAdapterResearch.Stamp(at,at+5L);
        Set<NtsPrivatePairAdapterResearch.Stamp> stamps=Collections.singleton(new NtsPrivatePairAdapterResearch.Stamp(checked,checked+5L));
        String name="btc-local-selftest-"+UUID.randomUUID().toString().replace("-","")+".db";
        LocalStrategyJournal j=LocalStrategyJournal.isolatedSynthetic(app,name);NtsProductWorkerChannelResearch c=null;AtomicBoolean active=new AtomicBoolean(true);
        try{
            empty(j);c=NtsProductWorkerChannelResearch.open(app,active::get,deadline(10000L));
            need(Boolean.TRUE.equals(c.call("warm","",0,0,deadline(90000L)).getJSONObject("result").opt("warm")),"actual synthetic positive Worker boot");
            need(Boolean.TRUE.equals(c.call("configure_explicit",PROFILE,7,3,deadline(10000L)).getJSONObject("result").opt("profile_accepted")),"explicit synthetic profile");
            boolean denied=false;try{c.call("take_native_pair","{}",7,3,deadline(1000L));}catch(IllegalStateException e){denied=true;}
            need(denied,"general pair dispatch excluded");Owner o=new Owner(c);
            NtsDualRollbackCoordinatorResearch.Verdict v=c.takeAndRehearse(21L,1L,7,3,deadline(10000L),PROFILE,o.fence,o.current,stamps,observed,()->true,j);
            need(v==NtsDualRollbackCoordinatorResearch.Verdict.MATCHED_REHEARSAL&&!c.observedPrivatePairRefusal(),"actual private transport and both original rollbacks refused");empty(j);
            v=c.takeAndRehearse(21L,1L,7,3,deadline(10000L),PROFILE,o.fence,o.current,stamps,observed,()->true,j);
            need(v==NtsDualRollbackCoordinatorResearch.Verdict.STALE&&c.observedPrivatePairRefusal(),"duplicate pair not refused");need(c.closeAndAwait(deadline(5000L)),"worker torn down");c=null;empty(j);return true;
        }finally{if(c!=null)c.closeAndAwait(deadline(5000L));j.close();need(app.deleteDatabase(name),"isolated fixture journal cleanup");}
    }
}
