"""Stage reject-only real native owner+private rollback path in disposable app.
Do not alter original module files in repository or permit publication."""
import hashlib,pathlib,sys
n=pathlib.Path(sys.argv[1]);instrumentation=pathlib.Path(sys.argv[2]);out=pathlib.Path(sys.argv[3])
def checked(p,h):
 b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==h,p;return b.decode()
def one(s,a,b):
 assert s.count(a)==1,a;return s.replace(a,b)
p=n/'NtsPrivatePairAdapterResearch.java';s=checked(p,'d96f5569f6782475eb20fc3ad5789bc001c97d75a1c3c27a8bede83ed6e3929e')
s=one(s,'    private NtsPrivatePairAdapterResearch(){}','''    /** Original real rolling decision guard is checked for BOTH endpoint legs
     * before and after every actual original SQLite dry-run stage. No
     * independent timestamp can waive raw native quote/minute/deadline rules. */
    static NtsDualRollbackCoordinatorResearch.Verdict rehearseBound(Receipt receipt,
                          NtsProductEpochFenceResearch fence,NtsProductEpochFenceResearch.Current current,
                          BooleanSupplier actualNativeFresh,LocalStrategyJournal journal,
                          java.util.function.BiPredicate<Long,Long> originalDecisionGuard){
        if(receipt==null)return NtsDualRollbackCoordinatorResearch.Verdict.STALE;
        Leg[] p=receipt.take(current);
        if(p==null||fence==null||journal==null||actualNativeFresh==null||originalDecisionGuard==null)
            return NtsDualRollbackCoordinatorResearch.Verdict.STALE;
        BooleanSupplier both=()->actualNativeFresh.getAsBoolean()&&
            originalDecisionGuard.test(p[0].at,p[0].marketTime)&&originalDecisionGuard.test(p[1].at,p[1].marketTime);
        return NtsDualRollbackCoordinatorResearch.run(fence,current,both,
            active->convert(journal.rehearseCurrent(p[0].ticket,p[0].limits,p[0].at,active)),
            active->convert(journal.rehearseCurrent(p[1].ticket,p[1].limits,p[1].at,active)));
    }
    private NtsPrivatePairAdapterResearch(){}''')
p.write_text(s)
p=n/'NtsProductWorkerChannelResearch.java';s=checked(p,'27f2eb7eff90eaf38bc0210809e33576ac7a107dd645259c157a0169cee20e22')
a=s.index('    NtsDualRollbackCoordinatorResearch.Verdict takeAndRehearse(');b=s.index('    private void failUI(){',a)
m=s[a:b].replace('takeAndRehearse(','takeAndRehearseBound(',1)
m=one(m,'BooleanSupplier actualNativeFresh,LocalStrategyJournal journal){','BooleanSupplier actualNativeFresh,LocalStrategyJournal journal,java.util.function.BiPredicate<Long,Long> originalDecisionGuard){')
m=one(m,'revision>=0&&ownerGeneration>0&&journal!=null&&guard.getAsBoolean()','revision>=0&&ownerGeneration>0&&journal!=null&&originalDecisionGuard!=null&&guard.getAsBoolean()')
m=one(m,'NtsPrivatePairAdapterResearch.rehearse(privateReceipt,fence,current,guard,journal)','NtsPrivatePairAdapterResearch.rehearseBound(privateReceipt,fence,current,guard,journal,originalDecisionGuard)')
s=s[:b]+m+s[b:];p.write_text(s)
p=n/'NtsSourceTurnoverPortLab.java';s=checked(p,'84f15d55f648dece32ccb28c52b0a9468337b623ce74a5a4ee9cd95d786d5653')
s=one(s,'import android.os.SystemClock;','import android.os.SystemClock;\nimport android.content.Context;\nimport android.database.Cursor;\nimport android.database.sqlite.SQLiteDatabase;')
s=one(s,'    private final NtsInitialEvidenceCapture.Handoff h;','''    private final NtsInitialEvidenceCapture.Handoff h;
    private final Object originalPane;
    private final NtsProductWorkerChannelResearch actualWorker;
    private final int ownerGeneration,ownerJob,profileRevision;
    private final String selectedRisk;
    private final NtsProductEpochFenceResearch fence=new NtsProductEpochFenceResearch();
    private final NtsProductEpochFenceResearch.Epoch epoch;
    private final LocalStrategyJournal actualJournal;
    private int actualCandidateTakes,actualMatched,actualWithheld;
    private static boolean emptyJournal(LocalStrategyJournal j){
        SQLiteDatabase db=j.getReadableDatabase();
        for(String table:LocalStrategyJournal.TABLES)try(Cursor c=db.rawQuery("SELECT count(*) FROM "+table,null)){
            if(!c.moveToFirst()||c.getLong(0)!=0)return false;
        }
        return true;
    }''')
s=one(s,'boolean firstSegment,long studyTarget)throws Exception{\n        this.h=h;this.bridge=bridge;this.firstSegment=firstSegment;',
'''boolean firstSegment,long studyTarget,Context context,Object pane,NtsProductWorkerChannelResearch worker,
            int generation,int job,int revision,String risk)throws Exception{
        this.h=h;this.bridge=bridge;this.firstSegment=firstSegment;
        originalPane=pane;actualWorker=worker;ownerGeneration=generation;ownerJob=job;profileRevision=revision;selectedRisk=risk;
        need(context!=null&&"com.btcaipro.app.ntsrollinglab".equals(context.getPackageName())&&pane!=null&&worker!=null&&
            generation>0&&job>0&&revision>=0&&risk!=null&&!risk.isEmpty()&&h.active.getAsBoolean(),"original real native handoff owner");
        epoch=fence.begin(pane,generation,job,revision,h.active.getAsBoolean());
        need(epoch!=null&&fence.bind(epoch,h.source,h.transport,worker),"actual native epoch bind");
        actualJournal=new LocalStrategyJournal(context);
        try{need(emptyJournal(actualJournal),"disposable original journal must start empty");}
        catch(RuntimeException failure){actualJournal.close();throw failure;}''')
s=one(s,'public static boolean run(Object handoff,Bridge bridge,boolean firstSegment,long studyTarget)throws Exception{','''public static boolean run(Object handoff,Bridge bridge,boolean firstSegment,long studyTarget,Context context,Object pane,
            NtsProductWorkerChannelResearch worker,int generation,int job,int revision,String risk)throws Exception{''')
s=one(s,'new NtsSourceTurnoverPortLab((NtsInitialEvidenceCapture.Handoff)handoff,bridge,firstSegment,studyTarget);','new NtsSourceTurnoverPortLab((NtsInitialEvidenceCapture.Handoff)handoff,bridge,firstSegment,studyTarget,context,pane,worker,generation,job,revision,risk);')
s=one(s,'.put("restStamps",x.initialStamps()).put("restStampCount",x.restStampMap.size())','.put("restStamps",x.initialStamps()).put("restStampCount",x.restStampMap.size())\n                .put("nativeEpochBound",true).put("ownerGeneration",x.ownerGeneration).put("ownerJob",x.ownerJob).put("profileRevision",x.profileRevision)')
s=one(s,'            x.finished=true;x.restStampMap.clear();x.finalObservedResearch=null;x.h.transport.close();x.rest.shutdownNow();','''            x.finished=true;
            // No release claim here: original poll retains owner until source,
            // reader, channel and pane really stop. Revocation is immediate.
            final boolean epochRevoked=x.fence.revoke(x.epoch,NtsProductEpochFenceResearch.Stop.OTHER)!=null;
            x.restStampMap.clear();x.finalObservedResearch=null;
            boolean empty=false;
            try{empty=emptyJournal(x.actualJournal);}catch(RuntimeException failure){empty=false;}
            finally{try{x.actualJournal.close();}catch(RuntimeException failure){empty=false;}}
            final boolean journalEmpty=empty;
            x.h.transport.close();x.rest.shutdownNow();''')
s=one(s,'.put("restMapCleared",x.restStampMap.isEmpty()).put("termination",x.h.transport.terminationSummary())','.put("restMapCleared",x.restStampMap.isEmpty()).put("nativeEpochRevoked",x.fence.phase()==NtsProductEpochFenceResearch.Phase.REVOKING)\n                    .put("journalEmpty",journalEmpty).put("termination",x.h.transport.terminationSummary())')
s=one(s,'            if(!workerOwnerRevoked)throw new IllegalStateException("old worker owner revoke unconfirmed; no retry");','            if(!workerOwnerRevoked||!journalEmpty||!epochRevoked)throw new IllegalStateException("old worker owner revoke or empty journal unconfirmed; no retry");')
s=one(s,'                mostRecent=b;\n                batchBounds=', '''                // Invalidate earlier current token before a new original action.
                fence.record(epoch,serial+1L,null,null,null,false);
                mostRecent=b;
                batchBounds=''')
s=one(s,'                if(d==RollingForegroundController.Decision.CANDIDATE)candidates++;','''                boolean candidate=d==RollingForegroundController.Decision.CANDIDATE;
                NtsStreamingProvider.PriorProofResearch proof=exactNativePrior;
                NtsProductEpochFenceResearch.Current token=fence.record(epoch,serial,b,a,proof,candidate);
                String rollback="NO_CANDIDATE";
                if(candidate){
                    candidates++;
                    need(token!=null,"actual final native current token missing");
                    java.util.function.BooleanSupplier fresh=()->active()&&h.clock.elapsed()<=deadline&&
                        mostRecent==b&&exactNativePrior==proof&&lastCurrentAck==a&&minuteAgrees&&
                        fence.owns(epoch,originalPane,ownerGeneration,ownerJob,profileRevision,h.source,h.transport,actualWorker)&&
                        fence.exact(token,epoch,b,a,proof)&&h.source.rollingProofCurrent(h.fixed,session)&&
                        h.transport.currentRollingAcknowledgement(a,session);
                    java.util.function.BiPredicate<Long,Long> rawTime=(at,marketTime)->
                        RollingDecisionGuard.current(b,h.clock.wall(),h.clock.elapsed(),at,marketTime,deadline);
                    need(fresh.getAsBoolean(),"actual final owner/source/current ACK stale");
                    actualCandidateTakes++;
                    NtsDualRollbackCoordinatorResearch.Verdict verdict=actualWorker.takeAndRehearseBound(
                        serial,session,profileRevision,ownerGeneration,deadline,selectedRisk,fence,token,
                        new HashSet<>(restStampMap.values()),new NtsPrivatePairAdapterResearch.Stamp(finalObservedResearch[0],finalObservedResearch[1]),
                        fresh,actualJournal,rawTime);
                    rollback=verdict.name();
                    need(verdict!=NtsDualRollbackCoordinatorResearch.Verdict.STALE&&fresh.getAsBoolean(),"actual private native rollback stale");
                    if(verdict==NtsDualRollbackCoordinatorResearch.Verdict.MATCHED_REHEARSAL)actualMatched++;
                    else actualWithheld++;
                }else need(token==null,"withheld decision must not authorize a pair");''')
s=one(s,'.put("restStampCount",restStampMap.size()).put("observedLow",finalObservedResearch[0]).put("observedHigh",finalObservedResearch[1])','.put("restStampCount",restStampMap.size()).put("observedLow",finalObservedResearch[0]).put("observedHigh",finalObservedResearch[1])\n                    .put("privateRollback",rollback).put("finalSerial",serial).put("rollbackEndedWall",h.clock.wall()).put("rollbackEndedElapsed",h.clock.elapsed())')
s=one(s,'.put("duration_met",duration)', '.put("duration_met",duration).put("actualCandidateTakes",actualCandidateTakes).put("actualMatched",actualMatched).put("actualWithheld",actualWithheld)')
p.write_text(s)
s=checked(instrumentation,'ee4147ec560a5420fc6abb70bf637328738f49290f033ca1c85c2244b3aa2c8e')
s=one(s,'try{return (Boolean)method(lab,"run",Object.class,driver,boolean.class,long.class).invoke(null,handoff,bridge,segment==1,0L);}', '''try{
            check(owner()&&privateChannel!=null&&field(cls,"job").getInt(pane)==profileRevision&&
                field(cls,"generation").getInt(pane)==generation&&LAB_PROFILE.equals(field(cls,"riskDraft").get(pane)),
                "exact original native owner and profile at handoff");
            String risk=(String)field(cls,"riskDraft").get(pane);
            return (Boolean)method(lab,"run",Object.class,driver,boolean.class,long.class,Context.class,Object.class,
                channelType,int.class,int.class,int.class,String.class).invoke(null,handoff,bridge,segment==1,0L,
                ctx,pane,privateChannel,generation,field(cls,"job").getInt(pane),profileRevision,risk);
        }''')
out.write_text(s)
