"""Stage exact isolated candidate. Current reference gate remains identical.
Only classify the original numeric escape after an actual worker callback.
No changes to source choice, deadlines, wire, risk, or publication."""
import sys,pathlib,hashlib
root=pathlib.Path(sys.argv[1])
expected={
 'NtsFixedSessionStudy.java':'521e96fd669572778a8cdb3e02e9fc29a30a88207ab46ff28ef4c068c19aa70e',
 'NtsStreamingProvider.java':'04e7b763f20fc8d2d5653c3419fd79abf10fa14402ff2121e3939920689741de',
 'NtsForegroundRolling.java':'c86fb4dbd5dbb76937c30bac927298bee6da7200efba9439285d348c90b81065'}
def patch(name,replacements):
 p=root/name;b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==expected[name],name
 s=b.decode()
 for old,new in replacements:
  assert s.count(old)==1,(name,old[:80],s.count(old))
  s=s.replace(old,new)
 p.write_text(s);print(name,hashlib.sha256(p.read_bytes()).hexdigest())
patch('NtsFixedSessionStudy.java',[
('        if(revoked||b==null||latest!=b)return false;\n        if(now==null', '        cutoffDiagnostic="current batch identity or already revoked";\n        if(revoked||b==null||latest!=b)return false;\n        if(now==null'),
('            revoke();return false;\n        }\n        NtsTimeLedger.Bounds live=ledger.current(now,network);',
 '            cutoffDiagnostic="current batch raw/identity/deadline refusal";\n            revoke();return false;\n        }\n        NtsTimeLedger.Bounds live=ledger.current(now,network);'),
('        if(live==null||live.low<fixed.low+d||live.high>fixed.high+d){revoke();return false;}',
 '''        if(live==null||live.low<fixed.low+d||live.high>fixed.high+d){
            cutoffDiagnostic=live==null?"current batch reference refused; ledger="+ledger.reason():
                "current batch fixed escape actual=["+live.low+","+live.high+"] fixed=["+(fixed.low+d)+","+(fixed.high+d)+"]";
            revoke();return false;
        }''')])
patch('NtsStreamingProvider.java',[
('''        if(!fixed.currentBatch(lastRollingProofBatch,now(),network))return fail("rolling reference handoff revoked");''',
 '''        // Exactly the original observation, retained before the original
        // fail() destroys the old proof. Only numeric containment escape
        // with healthy prior evidence can subsequently qualify for recovery.
        NtsTimeLedger.Point observed=now();
        NtsFixedSessionStudy.Batch batch=lastRollingProofBatch;
        if(!fixed.currentBatch(batch,observed,network)){
            try{
                String why=fixed.cutoffDiagnostic();
                if(terminalProofEvidence==null&&why.startsWith("current batch fixed escape actual=[")&&
                    "conditional reference available".equals(ledger.reason())&&index>=3&&corroboration.size()==index){
                    JSONObject last=new JSONObject(corroboration.get(index-1));
                    if(last.getLong("observedElapsed")<observed.elapsed&&last.getLong("observedWall")<=observed.wall){
                        deniedCoordinate=new JSONObject().put("phase","rolling_current_batch").put("stage","fixed_current")
                            .put("session",marketSession).put("generation",generation).put("network",network)
                            .put("pointWall",observed.wall).put("pointElapsed",observed.elapsed)
                            .put("batchWall",batch.last.wall).put("batchElapsed",batch.last.elapsed)
                            .put("acceptedCount",index).put("fixedReason",why).put("ledgerReason",ledger.reason())
                            .put("priorDeliveryWall",last.getLong("observedWall")).put("priorDeliveryElapsed",last.getLong("observedElapsed"))
                            .put("priorUid",last.getString("uid")).toString();
                        terminalProofEvidence=cutoffDiagnosticSnapshot();
                    }
                }
            }catch(Exception ignored){/* no classification without exact evidence */}
            return fail("rolling reference handoff revoked");
        }''')])
patch('NtsForegroundRolling.java',[
('''            case "native callback or reference revoked":case "native worker response deadline":''',
 '''            case "native callback or reference revoked":case "native callback fixed enclosure escaped":case "native worker response deadline":'''),
('''        if(!("fixed batch cutoff".equals(reason)||"native source refused fixed rolling proof".equals(reason))||''',
 '''        if(!("fixed batch cutoff".equals(reason)||"native source refused fixed rolling proof".equals(reason)||"native callback fixed enclosure escaped".equals(reason))||'''),
('''        if("native source refused fixed rolling proof".equals(reason)&&!"fixed reference escaped or raw point refused".equals(h.source.reason()))return false;
        JSONObject d=new JSONObject(proof.getString("denialEvidence"));''',
 '''        if("native source refused fixed rolling proof".equals(reason)&&!"fixed reference escaped or raw point refused".equals(h.source.reason()))return false;
        if("native callback fixed enclosure escaped".equals(reason)&&!"rolling reference handoff revoked".equals(h.source.reason()))return false;
        JSONObject d=new JSONObject(proof.getString("denialEvidence"));
        if("native callback fixed enclosure escaped".equals(reason)&&(!"rolling_current_batch".equals(d.optString("phase"))||
            !"fixed_current".equals(d.optString("stage"))||d.optLong("session",-1L)!=session))return false;'''),
('(?:fixed enclosure escaped|verify hull escape) actual=', '(?:fixed enclosure escaped|verify hull escape|current batch fixed escape) actual='),
('''        need(Boolean.TRUE.equals(ack.opt("callback_verified"))&&h.source.rollingProofCurrent(h.fixed,session),"native callback or reference revoked");''',
 '''        need(Boolean.TRUE.equals(ack.opt("callback_verified")),"native callback or reference revoked");
        if(!h.source.rollingProofCurrent(h.fixed,session)){
            callbackFixedEscape(mode,id,deadline);
            throw new IllegalStateException("native callback or reference revoked");
        }'''),
('''        need(bound!=null&&bound.length==10,"exact native as-of prior callback arithmetic refused");''',
 '''        if(bound==null||bound.length!=10){
            callbackFixedEscape(mode,id,deadline);
            throw new IllegalStateException("exact native as-of prior callback arithmetic refused");
        }'''),
('''    private JSONObject evaluate(String mode,JSONObject data,long deadline)throws Exception{''',
 '''    // Diagnostic-only terminal route after verified worker callback.
    // No native binding, ACK, take, state update or old session reuse.
    private void callbackFixedEscape(String mode,long id,long deadline)throws Exception{
        if(finished||!lease.active()||Thread.currentThread().isInterrupted()||id!=serial||
            h.transport.currentSession()!=session||!h.transport.readyForReads()||
            !"rolling reference handoff revoked".equals(h.source.reason()))return;
        JSONObject proof=h.source.proofDiagnosticSnapshot(),d;
        try{d=new JSONObject(proof.getString("denialEvidence"));}
        catch(Exception ignored){return;}
        if(!"rolling_current_batch".equals(d.optString("phase"))||!"fixed_current".equals(d.optString("stage"))||
            !"conditional reference available".equals(d.optString("ledgerReason"))||
            !d.optString("fixedReason").startsWith("current batch fixed escape actual=[")||
            d.optLong("session",-1L)!=session||d.optLong("batchWall",-1L)!=mostRecent.wall||
            d.optLong("batchElapsed",-1L)!=mostRecent.elapsed||
            d.optLong("pointElapsed",-1L)<mostRecent.elapsed||d.optLong("pointElapsed",Long.MAX_VALUE)>deadline||
            d.optLong("pointWall",-1L)<mostRecent.wall||
            d.optLong("acceptedCount",-1L)!=proof.optLong("acceptedCount",-2L))return;
        audit.record(new JSONObject().put("event","source_callback_refused").put("session",session)
            .put("wall",mostRecent.wall).put("elapsed",mostRecent.elapsed).put("first",mostRecent.first).put("next",mostRecent.next())
            .put("serial",id).put("mode",mode).put("deadline",deadline).put("ownerJob",ownerJob).put("ownerGeneration",ownerGeneration)
            .put("diagnostic",proof).put("ready",false).put("publish",false));
        throw new IllegalStateException("native callback fixed enclosure escaped");
    }
    private JSONObject evaluate(String mode,JSONObject data,long deadline)throws Exception{''')])
