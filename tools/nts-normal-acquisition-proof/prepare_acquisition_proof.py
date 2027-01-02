"""Hash-pinned test-only observer and exact existing 4h request-order candidate.
No original owner claim/market eligibility, proof mathematics, risk or REST budget changes."""
import hashlib,pathlib,sys
BASE={
 'ClosedAnalysisPane.java':'17d4d49ff9d2f39d6218e4aba55457a89efd5ca2f5e5e8f4649b9e7d02fda101',
 'NtsForegroundSession.java':'bba32df4404b8823f94f04bc7dcaad8f9941ee8c261580368fdef9dd7a185d13',
 'NtsNormalEvidenceRecorder.java':'5ec6cb7badc5898d35920690a0c8fc32d502da8074d6578eba6c279420162ce2',
 'NtsForegroundRolling.java':'425852e74916eafca167fa3d5681b2657409646e9b9153142abe2a5a8c405c56'}
def replace(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b,1)
def stage(root):
 def get(n):
  p=root/n;assert hashlib.sha256(p.read_bytes()).hexdigest()==BASE[n],n
  return p,p.read_text()
 p,s=get('ClosedAnalysisPane.java')
 s=replace(s,'volatile long firstCurrentElapsed=-1L,lastCompletedMinute=Long.MIN_VALUE;',
 '''volatile long firstCurrentElapsed=-1L,lastCompletedMinute=Long.MIN_VALUE;
        // Test-only provenance. Claim and actual market start are distinct original events.
        final long claimElapsed=lastAcquisitionStart();
        volatile long marketAcquisitionElapsed=-1L,lastCertifiedCurrentElapsed=-1L;''')
 s=replace(s,'void firstCurrent(long e){if(active()&&firstCurrentElapsed<0L)firstCurrentElapsed=e;}',
 '''void firstCurrent(long e){if(active()){if(firstCurrentElapsed<0L)firstCurrentElapsed=e;lastCertifiedCurrentElapsed=e;}}''')
 s=replace(s,'boolean markAcquisition(){if(!marketPermit())return false;markAcquisitionStart(SystemClock.elapsedRealtime());return active();}',
 '''boolean markAcquisition(){if(!marketPermit())return false;long e=SystemClock.elapsedRealtime();markAcquisitionStart(e);marketAcquisitionElapsed=e;return active();}''')
 p.write_text(s)
 p,s=get('NtsForegroundSession.java')
 s=replace(s,'import org.json.JSONObject;','import org.json.JSONObject;\nimport org.json.JSONArray;')
 s=replace(s,'    static Result run(Context context,ClosedAnalysisPane.NtsForegroundLease lease){',
 '''    private static void phase(JSONArray stages,String stage)throws Exception{
        stages.put(new JSONObject().put("stage",stage).put("elapsed",SystemClock.elapsedRealtime()).put("wall",System.currentTimeMillis()));
    }
    static Result run(Context context,ClosedAnalysisPane.NtsForegroundLease lease){''')
 s=replace(s,'NtsNormalEvidenceRecorder recorder=null;','NtsNormalEvidenceRecorder recorder=null;\n        final JSONArray acquisitionStages=new JSONArray();')
 s=replace(s,'final NtsNormalEvidenceRecorder proof=new NtsNormalEvidenceRecorder(context,lease);recorder=proof;',
 '''final NtsNormalEvidenceRecorder proof=new NtsNormalEvidenceRecorder(context,lease);recorder=proof;
            phase(acquisitionStages,"session_start");''')
 s=replace(s,'            lease.status("等待独立授时与安全行情窗口；未发布策略。");',
 '''            phase(acquisitionStages,"worker_configured");
            lease.status("等待独立授时与安全行情窗口；未发布策略。");
            phase(acquisitionStages,"preflight_start");''')
 s=replace(s,'            network=validatedNetwork(context);need(!network.isEmpty());',
 '''            phase(acquisitionStages,"preflight_accepted");
            network=validatedNetwork(context);need(!network.isEmpty());''')
 s=replace(s,'            need(provider.startForeground(lease));',
 '''            phase(acquisitionStages,"source_start");
            need(provider.startForeground(lease));''')
 s=replace(s,'            Thread.sleep(2L);','            phase(acquisitionStages,"source_current");\n            Thread.sleep(2L);')
 s=replace(s,'            need(lease.markAcquisition());',
 '''            phase(acquisitionStages,"opening_accepted");
            need(lease.markAcquisition());
            phase(acquisitionStages,"market_marked");''')
 s=replace(s,'            clean=lease.closeAndJoin();','            clean=lease.closeAndJoin();')
 s=replace(s,'                    if(lease.source!=null)recorder.source(lease.source);',
 '''                    recorder.acquisition(new JSONObject().put("ownerJob",lease.job).put("ownerGeneration",lease.generation)
                        .put("claimElapsed",lease.claimElapsed).put("marketAcquisitionElapsed",lease.marketAcquisitionElapsed)
                        .put("stages",acquisitionStages).put("ready",false).put("publish",false));
                    if(lease.source!=null)recorder.source(lease.source);''')
 p.write_text(s)
 p,s=get('NtsNormalEvidenceRecorder.java')
 s=replace(s,'    void source(NtsStreamingProvider provider)throws Exception{',
 '''    void acquisition(JSONObject receipt)throws Exception{
        need(receipt!=null&&receipt.getInt("ownerJob")==owner.job&&receipt.getInt("ownerGeneration")==owner.generation&&
            Boolean.FALSE.equals(receipt.opt("ready"))&&Boolean.FALSE.equals(receipt.opt("publish")),"actual acquisition owner receipt");
        save("acquisition.json",receipt.toString());
    }
    void source(NtsStreamingProvider provider)throws Exception{''')
 p.write_text(s)
 p,s=get('NtsForegroundRolling.java')
 s=replace(s,'if(firstCurrentElapsed<0L&&current){firstCurrentElapsed=b.elapsed;lease.firstCurrent(b.elapsed);}',
 '''if(current){if(firstCurrentElapsed<0L)firstCurrentElapsed=b.elapsed;lease.firstCurrent(b.elapsed);}''')
 # Same exact requested set. Only original 4h waiting and all raw/proven endpoint boundaries agree.
 s=replace(s,'return new RollingForegroundController.Step(b.next(),Boolean.TRUE.equals(r.opt("conditional_current"))&&minuteAgrees,names);',
 '''return new RollingForegroundController.Step(b.next(),Boolean.TRUE.equals(r.opt("conditional_current"))&&minuteAgrees,
                    NtsSettlementRefreshOrder.order(names,b.wall,batchBounds.low,batchBounds.high));''')
 p.write_text(s)
if __name__=='__main__':stage(pathlib.Path(sys.argv[1]))
