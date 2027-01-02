package expo.modules.btclocalanalysis;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;
import org.json.JSONObject;
import org.json.JSONException;

/**
 * Private Android SQLite prototype, not exposed to RN/WebView or used by the
 * current application. No API accepts an unvalidated strategy as executable.
 * A future integration must call original publication validation immediately
 * before the transactional check, then recheck live evidence before display.
 */
final class LocalStrategyJournal extends SQLiteOpenHelper {
    private static final String FILE="btc-local-strategy-preview-v1.db";
    private static final String[] TERMINAL={"已归档","已失效","已过期","触及TP3","触及止损","事件顺序不确定"};
    static final String[] TABLES={"strategy_ticket","strategy_event","strategy_candidate","strategy_config"};
    private final boolean testOnly;
    LocalStrategyJournal(Context context) {
        this(context,FILE,false);
    }
    private LocalStrategyJournal(Context context,String name,boolean synthetic) {
        super(context.getApplicationContext(),name,null,1);
        testOnly=synthetic;
        setWriteAheadLoggingEnabled(false);
    }
    static LocalStrategyJournal isolatedSynthetic(Context context,String name){
        if(name==null||!name.matches("btc-local-selftest-[0-9a-f]{32}\\.db"))
            throw new IllegalArgumentException("invalid isolated test name");
        return new LocalStrategyJournal(context,name,true);
    }
    String storeSyntheticForSelfTest(String source,LocalPublicationGate.Limits limits,long at) throws JSONException {
        if(!testOnly)throw new IllegalStateException("synthetic commit forbidden in real journal");
        return write(source,limits,at,true);
    }
    @Override public void onConfigure(SQLiteDatabase db) {
        super.onConfigure(db);
        db.setForeignKeyConstraintsEnabled(true);
        // No WAL is necessary for this foreground single-writer proof.
        try(Cursor c=db.rawQuery("PRAGMA journal_mode=DELETE",null)){
            if(!c.moveToFirst() || !"delete".equalsIgnoreCase(c.getString(0)))
                throw new IllegalStateException("unexpected journal mode");
        }
        db.execSQL("PRAGMA synchronous=FULL");
    }
    @Override public void onOpen(SQLiteDatabase db) {
        super.onOpen(db);
        try(Cursor c=db.rawQuery("PRAGMA quick_check",null)) {
            if(!c.moveToFirst() || !"ok".equals(c.getString(0)) || c.moveToNext())
                throw new IllegalStateException("策略存储完整性检查失败");
        }
        try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)) {
            if(c.moveToFirst()) throw new IllegalStateException("策略存储外键检查失败");
        }
    }
    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE strategy_config(version TEXT PRIMARY KEY,body TEXT NOT NULL)");
        db.execSQL("CREATE TABLE strategy_candidate(id TEXT PRIMARY KEY,at INTEGER NOT NULL,body TEXT NOT NULL)");
        db.execSQL("CREATE TABLE strategy_ticket(id TEXT PRIMARY KEY, signal INTEGER NOT NULL UNIQUE, expires INTEGER NOT NULL, body TEXT NOT NULL)");
        db.execSQL("CREATE INDEX ticket_expiry ON strategy_ticket(expires)");
        db.execSQL("CREATE TABLE strategy_event(seq INTEGER PRIMARY KEY,ticket TEXT NOT NULL REFERENCES strategy_ticket(id), at INTEGER NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL)");
        db.execSQL("CREATE INDEX journal ON strategy_event(ticket,seq)");
        for(String table:TABLES) for(String action:new String[]{"UPDATE","DELETE"})
            db.execSQL("CREATE TRIGGER protect_"+table+"_"+action+" BEFORE "+action+" ON "+table+
                " BEGIN SELECT RAISE(ABORT,'immutable'); END");
        db.execSQL("CREATE TRIGGER no_replace BEFORE INSERT ON strategy_ticket WHEN EXISTS(SELECT 1 FROM strategy_ticket WHERE id=NEW.id OR signal=NEW.signal) BEGIN SELECT RAISE(ABORT,'duplicate'); END");
        db.execSQL("CREATE TRIGGER no_event_replace BEFORE INSERT ON strategy_event WHEN EXISTS(SELECT 1 FROM strategy_event WHERE seq=NEW.seq) BEGIN SELECT RAISE(ABORT,'duplicate'); END");
    }
    @Override public void onUpgrade(SQLiteDatabase db,int oldVersion,int newVersion) {
        // Do not silently reset a risk journal on a version mismatch.
        throw new IllegalStateException("strategy journal migration required");
    }
    private static BigDecimal decimal(JSONObject o,String key) throws JSONException {
        return new BigDecimal(o.getString(key));
    }
    private static LocalPublicationGate.Plan plan(JSONObject json) throws JSONException {
        JSONObject p=json.getJSONObject("plan"),r=json.getJSONObject("risk");
        return new LocalPublicationGate.Plan(json.getString("id"),json.getLong("signal"),
            json.getLong("expires"),json.getInt("side"),decimal(p,"low"),decimal(p,"high"),
            decimal(r,"stop_loss"),decimal(r,"notional"));
    }
    private static void event(SQLiteDatabase db,String key,long at,String state,String note) {
        db.execSQL("INSERT INTO strategy_event(ticket,at,state,note) VALUES(?,?,?,?)",
            new Object[]{key,at,state,note});
    }
    /** Terminal set exactly matches the original lifecycle.py. Do not drop paused/expired-unrecorded plans. */
    private static final String ACTIVE="SELECT t.body,e.state FROM strategy_ticket t JOIN strategy_event e ON e.seq=(SELECT max(seq) FROM strategy_event WHERE ticket=t.id) WHERE e.state NOT IN (?,?,?,?,?,?)";
    /**
     * Internal storage primitive. Candidate must already have passed original
     * independent Python publication validation. This is NOT a public facing
     * method and current builds never invoke it. A failed write throws and
     * cannot be interpreted as successful publication.
     */
    String storeAfterIndependentValidation(String source,LocalPublicationGate.Limits limits,long at) throws JSONException {
        throw new IllegalStateException("real publication is disabled in this preview");
    }
    /** Same native transaction and cumulative checks, but ALWAYS rolls back both rows. */
    String rehearseAfterIndependentValidation(String source,LocalPublicationGate.Limits limits,long at) throws JSONException {
        return write(source,limits,at,false);
    }
    enum Rehearsal { ACCEPTED, DENIED, STALE }
    private static final class StaleEvidence extends RuntimeException {}
    private static void requireCurrent(BooleanSupplier current) {
        if(!current.getAsBoolean())throw new StaleEvidence();
    }
    /**
     * Rolling-only transaction proof. The exact native checkpoint must
     * survive the entire SQLite read/write/rollback, including the time
     * spent waiting for a transaction. STALE is not a completed decision.
     * This path has no commit option and never exposes a ticket.
     */
    Rehearsal rehearseCurrent(String source,LocalPublicationGate.Limits limits,long at,
                               BooleanSupplier current) throws JSONException {
        if(current==null)return Rehearsal.STALE;
        try {
            String denial=write(source,limits,at,false,current);
            requireCurrent(current); // after endTransaction/rollback
            return denial==null?Rehearsal.ACCEPTED:Rehearsal.DENIED;
        } catch(StaleEvidence e){return Rehearsal.STALE;}
    }
    // Deliberately isolated test-only commit path. This proves rollback for
    // a changing guard inside actual SQLite; it is NOT a real publication permit.
    Rehearsal storeSyntheticCurrentForSelfTest(String source,LocalPublicationGate.Limits limits,long at,
                                               BooleanSupplier current) throws JSONException {
        if(!testOnly)throw new IllegalStateException("synthetic commit forbidden in real journal");
        if(current==null)return Rehearsal.STALE;
        try {
            return write(source,limits,at,true,current)==null?Rehearsal.ACCEPTED:Rehearsal.DENIED;
        }catch(StaleEvidence e){return Rehearsal.STALE;}
    }
    private String write(String source,LocalPublicationGate.Limits limits,long at,boolean commit) throws JSONException {
        return write(source,limits,at,commit,()->true);
    }
    private String write(String source,LocalPublicationGate.Limits limits,long at,boolean commit,
                         BooleanSupplier current) throws JSONException {
        requireCurrent(current);
        if(limits==null) return "风险参数未核实";
        JSONObject json=new JSONObject(source);
        if(json.has("published") || !"BTC-USDT".equals(json.optString("symbol")) ||
            !"BingX".equals(json.optString("exchange")) || !"等待入场".equals(json.optString("status")))
            throw new IllegalArgumentException("策略快照异常");
        LocalPublicationGate.Plan candidate=plan(json);
        SQLiteDatabase db=getWritableDatabase();
        db.beginTransaction();
        try {
            requireCurrent(current); // after SQLite obtains the write transaction
            // Detect orphan/partial data, including an externally damaged journal.
            try(Cursor c=db.rawQuery("SELECT count(*) FROM strategy_ticket t WHERE NOT EXISTS(SELECT 1 FROM strategy_event e WHERE e.ticket=t.id)",null)){
                if(!c.moveToFirst()||c.getLong(0)!=0) throw new IllegalStateException("策略记录缺失");
            }
            boolean seen;
            try(Cursor c=db.rawQuery("SELECT 1 FROM strategy_ticket WHERE signal=? OR id=?",
                new String[]{Long.toString(candidate.signal),candidate.id})){seen=c.moveToFirst();}
            List<LocalPublicationGate.Plan> active=new ArrayList<>();
            try(Cursor c=db.rawQuery(ACTIVE,TERMINAL)){
                while(c.moveToNext()) active.add(plan(new JSONObject(c.getString(0))));
            }
            String denial=LocalPublicationGate.reject(candidate,active,seen,limits,at);
            requireCurrent(current); // after cumulative checks, including a denial
            if(denial!=null) return denial;
            json.put("published",at);
            db.execSQL("INSERT INTO strategy_ticket VALUES(?,?,?,?)",
                new Object[]{candidate.id,candidate.signal,candidate.expires,json.toString()});
            requireCurrent(current); // a raced partial write must roll back
            event(db,candidate.id,at,"等待入场","发布原始快照，尚未成交");
            requireCurrent(current); // both rows present inside transaction only
            if(commit)db.setTransactionSuccessful();
            return null;
        } finally {db.endTransaction();}
    }
    /** A process restart has unknown market-event order; never revive an old card as current. */
    void pauseAfterRestart(long at) throws JSONException {
        SQLiteDatabase db=getWritableDatabase();
        db.beginTransaction();
        try {
            ArrayList<String[]> changes=new ArrayList<>();
            try(Cursor c=db.rawQuery(ACTIVE,TERMINAL)){
                while(c.moveToNext()){
                    LocalPublicationGate.Plan old=plan(new JSONObject(c.getString(0)));
                    String next=old.expires<=at?"已过期":"监控暂停";
                    if(!next.equals(c.getString(1))) changes.add(new String[]{old.id,next});
                }
            }
            for(String[] change:changes) event(db,change[0],at,change[1],"重启或监控中断，期间时序未知");
            db.setTransactionSuccessful();
        } finally {db.endTransaction();}
    }
}
