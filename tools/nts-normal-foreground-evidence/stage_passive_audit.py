"""Test-only direct passive audit overlay. Exact normal core sources required.
No runtime injection. No candidate private pair, user risk, credentials or
fake current. Only for a separately built temporarily signed emulator APK."""
from pathlib import Path
import hashlib
def read(n,h):
 p=Path(n);assert hashlib.sha256(p.read_bytes()).hexdigest()==h;return p.read_text()
def one(s,a,b):
 assert s.count(a)==1,(a[:100],s.count(a));return s.replace(a,b)
rolling=read('NtsForegroundRolling.java.original','4b596a8e6c3f53543e6da5fa4605a20f8fc20b23ac8fd977b6285eca38e8f942')
session=read('NtsForegroundSession.java.original','7ddc87fef2668a76e1df6f20d05676a6de42ace9de30cc016395a3ae38f0fb73')
rolling=one(rolling,'    private final Display display;','''    private final Display display;
    private final NtsNormalEvidenceRecorder audit;
    private final String socketOwner=UUID.randomUUID().toString();
    private final long openedElapsed;
    private int steps;
    private final Set<Long> auditedMinutes=new TreeSet<>();''')
rolling=one(rolling,'Context context,NtsProductWorkerChannelResearch worker,Display display)throws Exception{\n        this.h=h;this.lease=lease;this.display=display;actualWorker=worker;','''Context context,NtsProductWorkerChannelResearch worker,Display display,NtsNormalEvidenceRecorder audit)throws Exception{
        this.h=h;this.lease=lease;this.display=display;actualWorker=worker;this.audit=audit;openedElapsed=h.clock.elapsed();''')
rolling=one(rolling,'Context context,NtsProductWorkerChannelResearch worker,Display display)throws Exception{\n        lease.rollingEntered();\n        NtsForegroundRolling x=new NtsForegroundRolling(h,lease,context,worker,display);','''Context context,NtsProductWorkerChannelResearch worker,Display display,NtsNormalEvidenceRecorder audit)throws Exception{
        lease.rollingEntered();
        NtsForegroundRolling x=new NtsForegroundRolling(h,lease,context,worker,display,audit);''')
rolling=one(rolling,'            x.initialStamps();lease.initialConfirmed(h.initialReads.size());','''            JSONArray stamps=x.initialStamps();lease.initialConfirmed(h.initialReads.size());
            audit.record(new JSONObject().put("event","segment_open").put("socket",x.socketOwner)
                .put("session",x.session).put("startWall",h.initial.startWall).put("startElapsed",h.initial.startElapsed)
                .put("initialWall",h.initial.wall).put("initialElapsed",h.initial.elapsed)
                .put("handoffWall",h.clock.wall()).put("handoffElapsed",x.openedElapsed)
                .put("restStamps",stamps).put("restStampCount",x.restStampMap.size())
                .put("nativeEpochBound",true).put("ownerGeneration",x.ownerGeneration)
                .put("ownerJob",x.ownerJob).put("profileRevision",x.profileRevision)
                .put("ready",false).put("publish",false));''')
rolling=one(rolling,'        }finally{\n            x.finished=true;','''        }finally{
            x.finished=true;
            // Only actual completed decisions; no generated gaps.
            try{audit.record(new JSONObject().put("event","rolling_end").put("kind",result.name())
                .put("completed_minutes",new JSONArray(x.auditedMinutes)).put("steps",x.steps)
                .put("duration_ms",h.clock.elapsed()-x.openedElapsed).put("same_socket",true)
                .put("ready",false).put("publish",false));}
            catch(Exception refused){/* independent replay will reject missing terminal record */}''')
rolling=one(rolling,'        if(l>u||a>b||l>=a&&u<=b)return false;\n        return true;','''        if(l>u||a>b||l>=a&&u<=b)return false;
        audit.record(new JSONObject().put("event","source_turnover").put("kind","ACTUAL_FIXED_ESCAPE")
            .put("wall",h.clock.wall()).put("elapsed",h.clock.elapsed()).put("sourceRevoked",true)
            .put("fixedLow",a).put("fixedHigh",b).put("actualLow",l).put("actualHigh",u)
            .put("completed_minutes",new JSONArray(auditedMinutes)).put("ready",false).put("publish",false));
        return true;''')
rolling=one(rolling,'JSONObject response=actualWorker.call(mode,raw,profileRevision,ownerGeneration,deadline);','JSONObject response=audit.call(actualWorker,mode,raw,deadline);')
rolling=one(rolling,'        need(proof!=null,"native source refused fixed rolling proof");','''        if(proof==null)audit.record(new JSONObject().put("event","source_proof_refused").put("session",session)
            .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("next",b.next())
            .put("diagnostic",h.source.proofDiagnosticSnapshot()).put("ready",false).put("publish",false));
        need(proof!=null,"native source refused fixed rolling proof");''')
rolling=one(rolling,'        if("step".equals(mode))rollingStamps(data);','        JSONArray stamps="step".equals(mode)?rollingStamps(data):new JSONArray();')
rolling=one(rolling,'        lastCallbackElapsed=h.clock.elapsed();','''        audit.record(new JSONObject().put("event","prior_slice_binding").put("serial",id).put("mode",mode)
            .put("firstIndex",bound[0]).put("acceptedCount",bound[1]).put("capturedWall",bound[2]).put("capturedElapsed",bound[3])
            .put("leftLow",bound[4]).put("leftHigh",bound[5]).put("rightLow",bound[6]).put("rightHigh",bound[7])
            .put("low",bound[8]).put("high",bound[9]).put("nativeMappingVerified",true)
            .put("restStamps",stamps).put("restStampCount",restStampMap.size()).put("ready",false).put("publish",false));
        lastCallbackElapsed=h.clock.elapsed();''')
rolling=one(rolling,'                need(batchBounds!=null,"fixed batch cutoff");','''                if(batchBounds==null)audit.record(new JSONObject().put("event","source_cutoff_refused").put("session",session)
                    .put("wall",b.wall).put("elapsed",b.elapsed).put("first",b.first).put("next",b.next())
                    .put("source",h.source.cutoffDiagnosticSnapshot()).put("ready",false).put("publish",false));
                need(batchBounds!=null,"fixed batch cutoff");''')
rolling=one(rolling,'                if(firstCurrentElapsed<0L&&current){firstCurrentElapsed=b.elapsed;lease.firstCurrent(b.elapsed);}','''                try{audit.record(new JSONObject().put("event","step").put("session",session).put("first",b.first)
                    .put("next",b.next()).put("wall",b.wall).put("elapsed",b.elapsed).put("accepted",ack.accepted)
                    .put("caught_up",ack.caughtUp).put("current",current).put("pending",pending).put("prepared",prepared)
                    .put("action",action).put("state",state).put("ready",false).put("publish",false));steps++;}
                catch(Exception refused){throw new IllegalStateException("actual passive audit refused");}
                if(firstCurrentElapsed<0L&&current){firstCurrentElapsed=b.elapsed;lease.firstCurrent(b.elapsed);}''')
rolling=one(rolling,'                if(candidate){\n\n','                String rollback="NO_CANDIDATE";\n                if(candidate){\n\n')
rolling=one(rolling,'                    need(verdict!=NtsDualRollbackCoordinatorResearch.Verdict.STALE&&fresh.getAsBoolean(),"actual private native rollback stale");','''                    rollback=verdict.name();
                    need(verdict!=NtsDualRollbackCoordinatorResearch.Verdict.STALE&&fresh.getAsBoolean(),"actual private native rollback stale");''')
rolling=one(rolling,'JSONObject v=actualWorker.call("take_frozen",raw,profileRevision,ownerGeneration,deadline).getJSONObject("result");','JSONObject v=audit.call(actualWorker,"take_frozen",raw,deadline).getJSONObject("result");')
rolling=one(rolling,'                lease.completed(minute);','''                lease.completed(minute);auditedMinutes.add(minute);
                try{audit.record(new JSONObject().put("event","completed").put("minute",minute).put("sequence",b.next())
                    .put("elapsed",h.clock.elapsed()).put("decision",d.name()).put("ready",false).put("publish",false)
                    .put("nativeAck",true).put("raw_and_dual_minute_agree",true).put("ackWall",currentAckWall)
                    .put("restStampCount",restStampMap.size()).put("observedLow",finalObservedResearch[0]).put("observedHigh",finalObservedResearch[1])
                    .put("privateRollback",rollback).put("finalSerial",serial).put("rollbackEndedWall",h.clock.wall()).put("rollbackEndedElapsed",h.clock.elapsed())
                    .put("ackElapsed",currentAckElapsed).put("callbackConfirmedElapsed",lastCallbackElapsed).put("decisionDeadline",deadline));}
                catch(Exception refused){throw new IllegalStateException("normal completed audit refused");}''')
session=one(session,'        String network="";\n        boolean clean=false;','        String network="";\n        boolean clean=false;\n        NtsNormalEvidenceRecorder recorder=null;')
session=one(session,'            NtsProductWorkerChannelResearch worker=','            final NtsNormalEvidenceRecorder proof=new NtsNormalEvidenceRecorder(context,lease);recorder=proof;\n            NtsProductWorkerChannelResearch worker=')
session=one(session,'need(worker.call("warm","",lease.job,lease.generation,SystemClock.elapsedRealtime()+90000L)','need(proof.call(worker,"warm","",SystemClock.elapsedRealtime()+90000L)')
session=one(session,'need(worker.call("configure_explicit",lease.risk,lease.job,lease.generation,SystemClock.elapsedRealtime()+10000L)','need(proof.call(worker,"configure_explicit",lease.risk,SystemClock.elapsedRealtime()+10000L)')
session=one(session,'JSONObject response=worker.call("initial",envelope,lease.job,lease.generation,deadline).getJSONObject("result");','JSONObject response=proof.call(worker,"initial",envelope,deadline).getJSONObject("result");')
session=one(session,'terminal[0]=NtsForegroundRolling.run(h,lease,context,worker,lease);','terminal[0]=NtsForegroundRolling.run(h,lease,context,worker,lease,proof);')
session=one(session,'            clean=lease.closeAndJoin();','''            clean=lease.closeAndJoin();
            if(recorder!=null){
                try{
                    if(lease.source!=null)recorder.source(lease.source);
                    recorder.record(new JSONObject().put("event","cleanup").put("end",terminal[0].name())
                        .put("readerJoined",clean).put("workerOwnerRevoked",lease.workerJoined)
                        .put("sourceJoined",lease.sourceJoined).put("socketJoined",lease.socketJoined)
                        .put("displayCleared",lease.displayCleared).put("termination",lease.socket==null?"":lease.socket.terminationSummary())
                        .put("networkEnded",lease.socket!=null&&lease.socket.networkEnded())
                        .put("timingFault",lease.socket!=null&&lease.socket.timingFailure()!=null)
                        .put("volumeFault",lease.socket!=null&&lease.socket.volumeRegression()).put("ready",false).put("publish",false));
                }catch(Exception incomplete){/* replay refuses incomplete evidence, no new current grant */}
                finally{try{recorder.close();}catch(Exception ignored){}}
            }''')
# Validate no new publication/retirement or synthetic runtime wiring.
for s in (rolling,session):
 assert "buttonResearch" not in s and "PLANNED_RETIREMENT" not in s and "storeSynthetic" not in s
Path('NtsForegroundRolling.java').write_text(rolling)
Path('NtsForegroundSession.java').write_text(session)
for n in ('NtsForegroundRolling.java','NtsForegroundSession.java'):print(n,hashlib.sha256(Path(n).read_bytes()).hexdigest())
