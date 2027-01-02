package expo.modules.btclocalanalysis;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.Bundle;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.*;

/** Offline disposable actual Android SQL test; all values are explicitly
 * synthetic original pinned fixture. No Internet permission, trading or
 * real profile. Mixed endpoint values are synthetic clock coordinates only. */
public final class NtsPrivatePairInstrumentation extends Instrumentation {
    private static void check(boolean ok,String code){if(!ok)throw new IllegalStateException(code);}
    private static final String PROFILE="{\"capital\":\"15000\",\"risk\":\"1\",\"cap\":\"150\",\"notional\":\"30000\",\"leverage\":\"2\",\"max_active\":2}";
    private static JSONObject fixture(Context app)throws Exception{
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        try(InputStream in=app.getAssets().open(NativeJournalSelfTest.ASSET)){
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){check(out.size()+n<=524288,"fixture cap");out.write(b,0,n);}
        }
        byte[] raw=out.toByteArray();StringBuilder h=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(raw))h.append(Character.forDigit((b>>4)&15,16)).append(Character.forDigit(b&15,16));
        check(NativeJournalSelfTest.SHA.equals(h.toString()),"original fixture hash");
        JSONObject x=new JSONObject(new String(raw,StandardCharsets.UTF_8));
        check("SYNTHETIC_TEST_ONLY_NEVER_TRADE".equals(x.getString("kind"))&&x.getInt("schema")==1&&x.getJSONArray("cases").length()==12,"fixture type");
        return x.getJSONArray("cases").getJSONObject(0);
    }
    private static final class Epoch {
        final NtsProductEpochFenceResearch fence=new NtsProductEpochFenceResearch();
        final NtsProductEpochFenceResearch.Epoch epoch=fence.begin(new Object(),1,1,1,true);
        final NtsProductEpochFenceResearch.Current current;
        Epoch(){
            check(fence.bind(epoch,new Object(),new Object(),new Object()),"synthetic owner");
            current=fence.record(epoch,1,new Object(),new Object(),new Object(),true);
            check(current!=null,"synthetic current");
        }
    }
    private static final class Pair {
        final JSONObject a,b;
        final NtsPrivatePairAdapterResearch.Stamp observed;
        final Set<NtsPrivatePairAdapterResearch.Stamp> stamps;
        Pair(JSONObject c)throws Exception{
            long at=c.getLong("at");JSONObject t=new JSONObject(c.getJSONObject("ticket").toString());
            JSONObject quote=new JSONObject().put("symbol",t.getString("symbol")).put("price",t.getString("price")).put("time",t.getLong("market_time"));
            a=new JSONObject().put("ticket",t).put("limits",new JSONObject(c.getJSONObject("limits").toString())).put("quote",quote).put("at",at);
            b=new JSONObject(a.toString());b.put("at",at+5L);JSONObject u=b.getJSONObject("ticket");
            u.put("created",at+5L).put("next_check",at+2005L);
            long checked=u.getJSONObject("contract").getLong("checked");
            u.getJSONObject("contract").put("checked",checked+5L);
            observed=new NtsPrivatePairAdapterResearch.Stamp(at,at+5L);
            stamps=Collections.singleton(new NtsPrivatePairAdapterResearch.Stamp(checked,checked+5L));
        }
        String raw(){return new JSONArray().put(a).put(b).toString();}
        NtsPrivatePairAdapterResearch.Receipt accept(Epoch e)throws Exception{
            return NtsPrivatePairAdapterResearch.accept(raw(),PROFILE,e.fence,e.current,stamps,observed,()->true);
        }
    }
    private static void empty(SQLiteDatabase db){
        for(String table:LocalStrategyJournal.TABLES)
            try(Cursor c=db.rawQuery("SELECT count(*) FROM "+table,null)){check(c.moveToFirst()&&c.getLong(0)==0,"table changed");}
        try(Cursor c=db.rawQuery("PRAGMA integrity_check",null)){check(c.moveToFirst()&&"ok".equals(c.getString(0)),"integrity");}
        try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)){check(!c.moveToFirst(),"foreign keys");}
    }
    private static boolean stale(NtsDualRollbackCoordinatorResearch.Verdict v){return v==NtsDualRollbackCoordinatorResearch.Verdict.STALE;}
    @Override public void onCreate(Bundle b){super.onCreate(b);start();}
    @Override public void onStart(){
        Bundle out=new Bundle();
        try{
            Context c=getTargetContext();check("org.btcaipro.privatepairresearch".equals(c.getPackageName()),"disposable only");
            JSONObject fixture=fixture(c);String originalFixture=fixture.toString();
            // Preserve original SQL race prerequisite, not substitute a mock.
            check(NtsDualRollbackSqliteResearch.run(c).startsWith("SYNTHETIC_DUAL_SQLITE_PASS"),"original double SQL regression");
            int mutations=0;
            for(int i=0;i<7;i++){
                Pair p=new Pair(fixture);Epoch e=new Epoch();
                switch(i){
                    case 0:p.b.getJSONObject("ticket").put("price","9");break;
                    case 1:p.b.getJSONObject("limits").put("budget","9");break;
                    case 2:p.b.getJSONObject("ticket").put("expires",0);break;
                    case 3:p.b.getJSONObject("ticket").getJSONObject("contract").put("checked",5);break;
                    case 4:p.b.put("at",5);break;
                    case 5:p.b.getJSONObject("quote").put("time",5);break;
                    default:p.a.getJSONObject("limits").put("budget","9");p.b.getJSONObject("limits").put("budget","9");break;
                }
                boolean refused=false;try{p.accept(e);}catch(IllegalArgumentException|JSONException x){refused=true;}
                check(refused,"mutated private pair accepted");check(originalFixture.equals(fixture.toString()),"synthetic fixture changed");mutations++;
            }
            String file="btc-local-selftest-"+UUID.randomUUID().toString().replace("-","")+".db";
            LocalStrategyJournal journal=LocalStrategyJournal.isolatedSynthetic(c,file);
            int races=0,guardChecks;
            try{
                Pair p=new Pair(fixture);Epoch e=new Epoch();
                NtsPrivatePairAdapterResearch.Receipt receipt=p.accept(e);
                AtomicInteger count=new AtomicInteger();
                check(NtsPrivatePairAdapterResearch.rehearse(receipt,e.fence,e.current,()->{count.incrementAndGet();return true;},journal)==
                    NtsDualRollbackCoordinatorResearch.Verdict.MATCHED_REHEARSAL,"actual two exact private rehearsals");
                guardChecks=count.get();check(guardChecks>=12,"actual guards insufficient");
                empty(journal.getReadableDatabase());
                check(stale(NtsPrivatePairAdapterResearch.rehearse(receipt,e.fence,e.current,()->true,journal)),"receipt duplicate");
                for(int fail=1;fail<=guardChecks;fail++){
                    Pair q=new Pair(fixture);Epoch f=new Epoch();NtsPrivatePairAdapterResearch.Receipt r=q.accept(f);
                    AtomicInteger n=new AtomicInteger();final int stop=fail;
                    check(stale(NtsPrivatePairAdapterResearch.rehearse(r,f.fence,f.current,()->{
                        if(n.incrementAndGet()==stop)f.fence.revoke(f.epoch,NtsProductEpochFenceResearch.Stop.VISIBILITY);
                        return true;
                    },journal)),"revocation accepted");
                    check(n.get()==stop,"guard boundary not reached");empty(journal.getReadableDatabase());races++;
                }
                Pair q=new Pair(fixture);Epoch f=new Epoch();NtsPrivatePairAdapterResearch.Receipt r=q.accept(f);
                Epoch foreign=new Epoch();
                check(stale(NtsPrivatePairAdapterResearch.rehearse(r,foreign.fence,foreign.current,()->true,journal))&&
                    stale(NtsPrivatePairAdapterResearch.rehearse(r,f.fence,f.current,()->true,journal)),"wrong owner or reuse");
                empty(journal.getReadableDatabase());
            }finally{
                journal.close();File path=c.getDatabasePath(file);c.deleteDatabase(file);
                check(!path.exists()&&!new File(path.getPath()+"-journal").exists()&&!new File(path.getPath()+"-wal").exists()&&!new File(path.getPath()+"-shm").exists(),"isolated file cleanup");
            }
            out.putString("stream","\nSYNTHETIC_PRIVATE_PAIR_PASS mutations="+mutations+" races="+races+" both_rollback=true one_use=true tables_empty=true publish=false\n");
            finish(Activity.RESULT_OK,out);
        }catch(Throwable x){
            // Only synthetic diagnostics, never private raw or unvalidated payload.
            out.putString("stream","\nSYNTHETIC_PRIVATE_PAIR_REFUSED "+x.getClass().getSimpleName()+": "+x.getMessage()+"\n");
            finish(Activity.RESULT_CANCELED,out);
        }
    }
}
