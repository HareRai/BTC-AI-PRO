package expo.modules.btclocalanalysis;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.io.File;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONObject;

/** Prepared Android instrumentation helper only; not wired to production.
 * Uses original pinned synthetic fixture and a unique isolated database.
 * Never opens the actual journal, calls a store/commit path, reads a user
 * profile, or evaluates any actual market. Each callback tests real original
 * rehearsal guards in both SQL transactions; actual emulator run still needed. */
final class NtsDualRollbackSqliteResearch {
    private static void require(boolean x,String label){if(!x)throw new IllegalStateException("synthetic dual rollback: "+label);}
    private static JSONObject fixture(Context app)throws Exception{
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        try(InputStream in=app.getAssets().open(NativeJournalSelfTest.ASSET)){
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){require(out.size()+n<=524288,"fixture cap");out.write(b,0,n);}
        }
        byte[] raw=out.toByteArray();StringBuilder hex=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(raw))
            hex.append(Character.forDigit((b>>4)&15,16)).append(Character.forDigit(b&15,16));
        require(NativeJournalSelfTest.SHA.equals(hex.toString()),"exact original pinned fixture");
        JSONObject x=new JSONObject(new String(raw,StandardCharsets.UTF_8));
        require("SYNTHETIC_TEST_ONLY_NEVER_TRADE".equals(x.getString("kind"))&&x.getInt("schema")==1&&
                x.getJSONArray("cases").length()==12,"fixture type");
        JSONObject c=x.getJSONArray("cases").getJSONObject(0);
        require(c.getString("label").startsWith("synthetic-"),"case marker");return c;
    }
    private static LocalPublicationGate.Limits limits(JSONObject c)throws Exception{
        JSONObject p=c.getJSONObject("limits");
        return new LocalPublicationGate.Limits(new BigDecimal(p.getString("budget")),new BigDecimal(p.getString("notional")),p.getInt("max_active"));
    }
    private static void empty(SQLiteDatabase db){
        for(String table:LocalStrategyJournal.TABLES)
            try(Cursor c=db.rawQuery("SELECT count(*) FROM "+table,null)){
                require(c.moveToFirst()&&c.getLong(0)==0,"unchanged table "+table);
            }
        try(Cursor c=db.rawQuery("PRAGMA integrity_check",null)){require(c.moveToFirst()&&"ok".equals(c.getString(0)),"integrity");}
        try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)){require(!c.moveToFirst(),"foreign keys");}
    }
    private static NtsDualRollbackCoordinatorResearch.Outcome result(LocalStrategyJournal.Rehearsal r){
        return r==LocalStrategyJournal.Rehearsal.ACCEPTED?NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED:
            r==LocalStrategyJournal.Rehearsal.DENIED?NtsDualRollbackCoordinatorResearch.Outcome.DENIED:NtsDualRollbackCoordinatorResearch.Outcome.STALE;
    }
    private static final class FixtureEpoch {
        final NtsProductEpochFenceResearch fence=new NtsProductEpochFenceResearch();
        final NtsProductEpochFenceResearch.Epoch epoch=fence.begin(new Object(),1,1,1,true);
        final NtsProductEpochFenceResearch.Current now;
        FixtureEpoch(){
            require(fence.bind(epoch,new Object(),new Object(),new Object()),"synthetic owner");
            now=fence.record(epoch,1,new Object(),new Object(),new Object(),true);
            require(now!=null,"synthetic ack");
        }
        void revoke(){require(fence.revoke(epoch,NtsProductEpochFenceResearch.Stop.VISIBILITY)!=null,"synthetic revoke");}
    }
    static String run(Context context)throws Exception{
        Context app=context.getApplicationContext();JSONObject c=fixture(app);
        String body=c.getJSONObject("ticket").toString();long at=c.getLong("at");
        LocalPublicationGate.Limits original=limits(c);
        String file="btc-local-selftest-"+UUID.randomUUID().toString().replace("-","")+".db";
        require(!app.getDatabasePath(file).exists(),"isolated database collision");
        LocalStrategyJournal journal=LocalStrategyJournal.isolatedSynthetic(app,file);
        int races=0;
        try{
            for(int stage=0;stage<2;stage++)for(int failAt=1;failAt<=6;failAt++){
                final int target=stage,check=failAt;
                FixtureEpoch e=new FixtureEpoch();AtomicInteger low=new AtomicInteger(),high=new AtomicInteger();
                NtsDualRollbackCoordinatorResearch.Verdict verdict=NtsDualRollbackCoordinatorResearch.run(e.fence,e.now,()->true,
                    active->result(journal.rehearseCurrent(body,original,at,()->{
                        if(low.incrementAndGet()==check&&target==0)e.revoke();
                        return active.getAsBoolean();
                    })),
                    active->result(journal.rehearseCurrent(body,original,at,()->{
                        if(high.incrementAndGet()==check&&target==1)e.revoke();
                        return active.getAsBoolean();
                    })));
                require(verdict==NtsDualRollbackCoordinatorResearch.Verdict.STALE,"revoke in tx "+target+"/"+check);
                require(target==0?low.get()==check&&high.get()==0:low.get()==6&&high.get()==check,"exact transaction guards");
                empty(journal.getReadableDatabase());races++;
            }
            FixtureEpoch e=new FixtureEpoch();AtomicInteger a=new AtomicInteger(),b=new AtomicInteger();
            NtsDualRollbackCoordinatorResearch.Verdict match=NtsDualRollbackCoordinatorResearch.run(e.fence,e.now,()->true,
                active->result(journal.rehearseCurrent(body,original,at,()->{a.incrementAndGet();return active.getAsBoolean();})),
                active->result(journal.rehearseCurrent(body,original,at,()->{b.incrementAndGet();return active.getAsBoolean();})));
            require(match==NtsDualRollbackCoordinatorResearch.Verdict.MATCHED_REHEARSAL&&a.get()==6&&b.get()==6,"both dry runs accepted");
            empty(journal.getReadableDatabase());
            FixtureEpoch d=new FixtureEpoch();
            // Original cumulative risk gate independently refuses a positive
            // synthetic candidate using an intentionally tiny synthetic limit.
            LocalPublicationGate.Limits deny=new LocalPublicationGate.Limits(new BigDecimal("0.000000001"),original.notional,original.maxActive);
            NtsDualRollbackCoordinatorResearch.Verdict result=NtsDualRollbackCoordinatorResearch.run(d.fence,d.now,()->true,
                active->result(journal.rehearseCurrent(body,original,at,active)),
                active->result(journal.rehearseCurrent(body,deny,at,active)));
            require(result==NtsDualRollbackCoordinatorResearch.Verdict.WITHHELD,"one real original denial");empty(journal.getReadableDatabase());
            require(races==12,"complete race grid");
        }finally{
            journal.close();File path=app.getDatabasePath(file);app.deleteDatabase(file);
            require(!path.exists()&&!new File(path.getPath()+"-journal").exists()&&!new File(path.getPath()+"-wal").exists()&&!new File(path.getPath()+"-shm").exists(),"isolated file removed");
        }
        return "SYNTHETIC_DUAL_SQLITE_PASS races=12 both_rollback=true one_denial=true tables_empty=true publish=false";
    }
}
