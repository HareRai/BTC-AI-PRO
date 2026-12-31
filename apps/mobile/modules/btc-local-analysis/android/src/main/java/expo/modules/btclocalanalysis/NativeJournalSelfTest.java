package expo.modules.btclocalanalysis;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteConstraintException;
import android.database.sqlite.SQLiteDatabase;
import java.io.InputStream;
import java.io.File;
import java.io.ByteArrayOutputStream;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONArray;
import org.json.JSONObject;

/** Purely synthetic, private Android SQLite test. Never receives the user's
 * reference settings, market data or the actual strategy journal.
 */
final class NativeJournalSelfTest {
    static final String ASSET="btc-local/synthetic-journal-fixtures.json";
    static final String SHA="782910de17d7d553e2e1deb6f099100cd7d7895fedcfa87583f551d16584c1de";
    private NativeJournalSelfTest(){}
    static boolean available(Context context){
        try(InputStream ignored=context.getAssets().open(ASSET)){return true;}
        catch(Exception e){return false;}
    }
    private static void require(boolean value,String check){
        if(!value)throw new IllegalStateException("selftest failed: "+check);
    }
    private static String checksum(byte[] bytes)throws Exception{
        StringBuilder result=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))
            result.append(Character.forDigit((b>>4)&15,16)).append(Character.forDigit(b&15,16));
        return result.toString();
    }
    private static JSONArray fixture(Context context)throws Exception{
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        try(InputStream in=context.getAssets().open(ASSET)){
            byte[] buf=new byte[4096];int n;
            while((n=in.read(buf))!=-1){
                require(out.size()+n<=524288,"fixture size");
                out.write(buf,0,n);
            }
        }
        byte[] data=out.toByteArray();
        require(SHA.equals(checksum(data)),"fixture hash");
        JSONObject root=new JSONObject(new String(data,StandardCharsets.UTF_8));
        require("SYNTHETIC_TEST_ONLY_NEVER_TRADE".equals(root.getString("kind"))
            && root.getInt("schema")==1,"fixture marker");
        JSONArray cases=root.getJSONArray("cases");
        require(cases.length()==12,"fixture count");
        return cases;
    }
    private static LocalPublicationGate.Limits limits(JSONObject c)throws Exception{
        JSONObject p=c.getJSONObject("limits");
        return new LocalPublicationGate.Limits(new BigDecimal(p.getString("budget")),
            new BigDecimal(p.getString("notional")),p.getInt("max_active"));
    }
    private static long count(SQLiteDatabase db,String table){
        // Internal table-name call sites below are constants, never user input.
        try(Cursor c=db.rawQuery("SELECT count(*) FROM "+table,null)){
            require(c.moveToFirst(),"count");
            return c.getLong(0);
        }
    }
    private static String single(SQLiteDatabase db,String sql,String...args){
        try(Cursor c=db.rawQuery(sql,args)){require(c.moveToFirst(),"missing row");return c.getString(0);}
    }
    private static void empty(SQLiteDatabase db){
        require(count(db,"strategy_ticket")==0&&count(db,"strategy_event")==0,"rollback");
    }
    private static void denied(SQLiteDatabase db,String sql,Object...args){
        try{if(args.length==0)db.execSQL(sql);else db.execSQL(sql,args);}
        catch(SQLiteConstraintException expected){return;}
        throw new IllegalStateException("synthetic immutable constraint did not reject");
    }
    static String run(Context context)throws Exception{
        Context app=context.getApplicationContext();
        JSONArray cases=fixture(app);
        // Generated noncolliding, strictly isolated file, never the real journal name.
        String name="btc-local-selftest-"+UUID.randomUUID().toString().replace("-","")+".db";
        require(!app.getDatabasePath(name).exists(),"test file collision");
        LocalStrategyJournal journal=null;
        boolean complete=false;
        try {
            journal=LocalStrategyJournal.isolatedSynthetic(app,name);
            for(int i=0;i<cases.length();i++){
                JSONObject c=cases.getJSONObject(i);
                require(c.getString("label").startsWith("synthetic-"),"fixture case");
                require(journal.rehearseAfterIndependentValidation(c.getJSONObject("ticket").toString(),
                    limits(c),c.getLong("at"))==null,"positive rollback "+i);
                empty(journal.getReadableDatabase());
            }
            // Only this isolated test database permits a synthetic commit.
            JSONObject first=cases.getJSONObject(0),ticket=first.getJSONObject("ticket");
            long at=first.getLong("at"),signal=ticket.getLong("signal"),expires=ticket.getLong("expires");
            String id=ticket.getString("id"),body=ticket.toString();
            // Exact same real SQLite write path, but never the real journal.
            // Lose the native checkpoint at each internal boundary, including
            // between ticket/event inserts and after both inserts. The last
            // rehearsal boundary is after the actual transaction rollback.
            for(int rejectAt=1;rejectAt<=6;rejectAt++){
                AtomicInteger calls=new AtomicInteger();
                final int failAt=rejectAt;
                require(journal.rehearseCurrent(body,limits(first),at,
                    ()->calls.incrementAndGet()!=failAt)==LocalStrategyJournal.Rehearsal.STALE,
                    "stale rolling rehearsal "+rejectAt);
                require(calls.get()==rejectAt,"stale rehearsal stops at checkpoint "+rejectAt);
                empty(journal.getReadableDatabase());
            }
            for(int rejectAt=1;rejectAt<=5;rejectAt++){
                AtomicInteger calls=new AtomicInteger();
                final int failAt=rejectAt;
                require(journal.storeSyntheticCurrentForSelfTest(body,limits(first),at,
                    ()->calls.incrementAndGet()!=failAt)==LocalStrategyJournal.Rehearsal.STALE,
                    "stale isolated atomic commit "+rejectAt);
                require(calls.get()==rejectAt,"stale atomic write stops at checkpoint "+rejectAt);
                empty(journal.getReadableDatabase());
            }
            AtomicInteger fresh=new AtomicInteger();
            require(journal.rehearseCurrent(body,limits(first),at,()->{fresh.incrementAndGet();return true;})
                ==LocalStrategyJournal.Rehearsal.ACCEPTED&&fresh.get()==6,"current transaction rollback");
            empty(journal.getReadableDatabase());
            require(journal.storeSyntheticCurrentForSelfTest(body,limits(first),at,()->true)
                ==LocalStrategyJournal.Rehearsal.ACCEPTED,"current isolated synthetic commit");
            SQLiteDatabase db=journal.getReadableDatabase();
            require(count(db,"strategy_ticket")==1&&count(db,"strategy_event")==1,"atomic pair");
            String frozen=single(db,"SELECT body FROM strategy_ticket WHERE id=?",id);
            require(new JSONObject(frozen).getLong("published")==at,"publication timestamp");
            journal.close();
            journal=LocalStrategyJournal.isolatedSynthetic(app,name);
            db=journal.getWritableDatabase();
            require(frozen.equals(single(db,"SELECT body FROM strategy_ticket WHERE id=?",id)),"restart snapshot");
            require("重复或过期信号".equals(journal.storeSyntheticForSelfTest(body,limits(first),at)),"duplicate");
            require(journal.rehearseCurrent(body,limits(first),at,()->true)
                ==LocalStrategyJournal.Rehearsal.DENIED,"current cumulative denial");
            AtomicInteger deniedCalls=new AtomicInteger();
            require(journal.rehearseCurrent(body,limits(first),at,()->deniedCalls.incrementAndGet()!=3)
                ==LocalStrategyJournal.Rehearsal.STALE&&deniedCalls.get()==3,"stale cumulative denial is incomplete");
            require(count(db,"strategy_ticket")==1&&count(db,"strategy_event")==1,"duplicate no mutation");
            denied(db,"UPDATE strategy_ticket SET body='{}'");
            denied(db,"DELETE FROM strategy_ticket");
            denied(db,"INSERT OR REPLACE INTO strategy_ticket VALUES(?,?,?,?)",id,signal,expires,"{}");
            denied(db,"UPDATE strategy_event SET state='已归档'");
            denied(db,"DELETE FROM strategy_event");
            denied(db,"INSERT INTO strategy_event(ticket,at,state,note) VALUES(?,?,?,?)",
                "synthetic-missing",at,"已归档","synthetic");
            journal.pauseAfterRestart(at+1);
            require(count(db,"strategy_event")==2,"pause append");
            require("监控暂停".equals(single(db,"SELECT state FROM strategy_event ORDER BY seq DESC LIMIT 1")),"paused");
            journal.pauseAfterRestart(at+2);
            require(count(db,"strategy_event")==2,"pause idempotent");
            journal.pauseAfterRestart(expires);
            require(count(db,"strategy_event")==3,"expiry append");
            require("已过期".equals(single(db,"SELECT state FROM strategy_event ORDER BY seq DESC LIMIT 1")),"expired");
            require(frozen.equals(single(db,"SELECT body FROM strategy_ticket WHERE id=?",id)),"immutable snapshot");
            require("ok".equals(single(db,"PRAGMA integrity_check")),"integrity");
            try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)){require(!c.moveToFirst(),"foreign keys");}
            complete=true;
        } finally {
            if(journal!=null)journal.close();
            File file=app.getDatabasePath(name);
            if(file.exists()||new File(file.getPath()+"-journal").exists()||
                new File(file.getPath()+"-wal").exists()||new File(file.getPath()+"-shm").exists()){
                app.deleteDatabase(name);
                require(!file.exists()&&!new File(file.getPath()+"-journal").exists()&&
                    !new File(file.getPath()+"-wal").exists()&&!new File(file.getPath()+"-shm").exists(),"isolated cleanup");
            }
        }
        require(complete,"execution");
        return "存储自检通过（模拟）\n12组合成策略回滚后0记录；6个回滚时序与5个隔离提交时序断点均拒绝并保留原记录；保存、重启、去重、只追加暂停/过期、不可变、完整性与外键通过。独立测试数据库已清理。未发布真实策略。";
    }
}
