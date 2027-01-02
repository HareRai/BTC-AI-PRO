"""Exact temporary lifecycle-only adaptation of previously staged native path."""
import pathlib,hashlib,sys
n=pathlib.Path(sys.argv[1]);ins=pathlib.Path(sys.argv[2])
def checked(p,d):
 b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==d,p;return b.decode()
def one(s,a,b):
 assert s.count(a)==1,a;return s.replace(a,b)
p=n/'NtsSourceTurnoverPortLab.java';s=checked(p,'b8179347ac3e787413a1c44af1e01cef62e8c1946baf13847be4c28fd24c7f49')
s=one(s,'        boolean revokeWorkerOwner()throws Exception;','        boolean revokeWorkerOwner()throws Exception;\n        String requestOriginalStop()throws Exception;')
s=one(s,'    private String turnoverKind="";','    private String turnoverKind="";\n    private String actualStop="";')
s=one(s,'            final boolean epochRevoked=x.fence.revoke(x.epoch,NtsProductEpochFenceResearch.Stop.OTHER)!=null;','''            NtsProductEpochFenceResearch.Stop why=x.actualStop.isEmpty()?NtsProductEpochFenceResearch.Stop.OTHER:NtsProductEpochFenceResearch.Stop.valueOf(x.actualStop);
            final boolean epochRevoked=x.fence.revoke(x.epoch,why)!=null;''')
s=one(s,'.put("controlledCut",false).put("turnoverKind",x.turnoverKind)','.put("controlledCut",false).put("turnoverKind",x.turnoverKind).put("actualStop",x.actualStop)')
a='''                if(firstSegment&&firstCurrentElapsed>=0L&&b.elapsed-firstCurrentElapsed>=240000L&&'''
s=one(s,a,'''                // A real original UI action after at least two confirmed
                // minutes, with no outstanding REST/prepare. No synthetic
                // source fault or hidden change to the owner.
                if(actualStop.isEmpty()&&decisions.size()>=2&&current&&!pending&&!prepared){
                    try{
                        need(h.active.getAsBoolean()&&h.source.rollingProofCurrent(h.fixed,session)&&h.transport.currentRollingAcknowledgement(ack,session),"actual current before user stop");
                        actualStop=bridge.requestOriginalStop();
                        need(Arrays.asList("USER","VISIBILITY","RISK_CHANGE").contains(actualStop)&&!h.active.getAsBoolean(),
                            "original user cancellation did not revoke active predicate");
                        naturalStop=true;
                        bridge.trace(new JSONObject().put("event","original_lifecycle_stop").put("kind",actualStop)
                            .put("wall",h.clock.wall()).put("elapsed",h.clock.elapsed()).put("completed_minutes",new JSONArray(decisions))
                            .put("originalActive",false).put("ready",false).put("publish",false));
                        return;
                    }catch(Exception e){throw new IllegalStateException("actual original UI cancellation refused",e);}
                }
'''+a)
# No planned retirement or actual source escape qualifies this study.
s=one(s,'            catch(Exception failure){\n                if(firstSegment&&x.qualifyActualEscape(failure))return true;\n                throw failure;\n            }','            catch(Exception failure){throw failure;}')
s=one(s,'        boolean duration=naturalStop&&!firstSegment&&firstCurrentElapsed>=0L&&h.clock.elapsed()-firstCurrentElapsed>=240000L&&h.active.getAsBoolean();','        boolean duration=naturalStop&&!actualStop.isEmpty()&&!h.active.getAsBoolean();')
s=one(s,'.put("controlled_cut",false).put("turnoverKind",turnoverKind));','.put("controlled_cut",false).put("turnoverKind",turnoverKind).put("actualStop",actualStop));')
s=one(s,'        return (firstSegment?plannedRetired:duration)&&steps>20&&decisions.size()>=2;','        return duration&&steps>20&&decisions.size()>=2&&!plannedRetired&&turnoverKind.isEmpty();')
p.write_text(s)
s=checked(ins,'0cb1c3083a1ae95edba8c671702694720bbfcbc7eeabb536ba8665d04b4b48a5')
s=one(s,'    private String turnoverKind="",originalNetwork="";','    private String turnoverKind="",originalNetwork="",stopCase="";\n    private Object cancelledPane;')
s=one(s,'    @Override public void onCreate(Bundle b){super.onCreate(b);start();}','''    @Override public void onCreate(Bundle b){super.onCreate(b);stopCase=b.getString("stopCase","");start();}''')
s=one(s,'            if(m.getName().equals("revokeWorkerOwner"))return revokePrivate();','''            if(m.getName().equals("requestOriginalStop"))return actualOriginalStop(ctx);
            if(m.getName().equals("revokeWorkerOwner"))return revokePrivate();''')
s=one(s,'    void save(Context ctx,String name,String data)throws IOException{','''    String actualOriginalStop(Context ctx)throws Exception{
        check(owner()&&nativeActive!=null&&nativeActive.getAsBoolean()&&privateChannel!=null&&provider!=null,
            "actual live owner before original cancellation");
        Object original=pane;int oldGeneration=generation,oldJob=profileRevision;
        JSONObject before=point();
        main(()->{
            check(owner()&&field(cls,"rollingRunning").getBoolean(original)&&field(cls,"job").getInt(original)==oldJob&&
                ((AtomicBoolean)field(cls,"OWNER").get(null)).get(),"original active UI owner");
            if("USER".equals(stopCase)){
                android.widget.Button button=(android.widget.Button)field(cls,"dualRefresh").get(original);
                check(button.isEnabled()&&button.performClick(),"actual original stop button refused");
            }else if("VISIBILITY".equals(stopCase)){
                check(a.moveTaskToBack(true),"actual Android background request refused");
            }else if("RISK_CHANGE".equals(stopCase)){
                JSONObject revised=new JSONObject(LAB_PROFILE);revised.put("cap","140");
                method(cls,"setRiskDraft",String.class).invoke(original,revised.toString());
            }else throw new IllegalStateException("unknown exact lifecycle case");
        });
        // Wait ONLY for original asynchronous OS visibility/lifecycle action,
        // not for a new market or strategy. Existing market/current gates
        // remain unchanged, and no new worker action is dispatched.
        long until=SystemClock.elapsedRealtime()+5000L;
        AtomicBoolean revoked=new AtomicBoolean(false);
        while(SystemClock.elapsedRealtime()<until&&!revoked.get()){
            main(()->{
                String risk=(String)field(cls,"riskDraft").get(original);
                boolean changed="USER".equals(stopCase)?LAB_PROFILE.equals(risk):
                    "VISIBILITY".equals(stopCase)?risk.isEmpty()&&((View)original).getWindowVisibility()!=View.VISIBLE:
                    "140".equals(new JSONObject(risk).optString("cap"));
                revoked.set(changed&&field(cls,"generation").getInt(original)>oldGeneration&&
                    !field(cls,"rollingRunning").getBoolean(original)&&
                    field(cls,"pendingRollingRecovery").get(original)==null&&!nativeActive.getAsBoolean()&&
                    ((AtomicBoolean)field(cls,"OWNER").get(null)).get());
            });
            if(!revoked.get())Thread.sleep(25L);
        }
        check(revoked.get()&&!owner()&&sameNetwork(ctx),"original lifecycle cancellation did not revoke");
        cancelledPane=original;
        global(new JSONObject().put("event","original_user_cancel").put("kind",stopCase).put("before",before).put("point",point())
            .put("oldGeneration",oldGeneration).put("newGeneration",field(cls,"generation").getInt(original))
            .put("job",oldJob).put("originalActive",false).put("ownerStillHeld",true).put("noPendingRecovery",true)
            .put("ready",false).put("publish",false));
        return stopCase;
    }
    void save(Context ctx,String name,String data)throws IOException{''')
s=one(s,'        check(which==2||!turnoverKind.isEmpty(),"actual first source retirement missing");\n        String rendered=js("typeof strategy===\'undefined\'?\'\':strategy.textContent",SystemClock.elapsedRealtime()+1000L);\n        check(rendered!=null&&new JSONTokener(rendered).nextValue() instanceof String&&!rendered.contains("本分钟独立实时分析快照"),"no live strategy rendering");',
'''        check(cancelledPane==pane&&!owner()&&nativeActive!=null&&!nativeActive.getAsBoolean()&&turnoverKind.isEmpty(),
            "actual original cancellation required, never a retry");
        // Owner-gated evaluation is intentionally disabled after cancel.
        // Original WebView is destroyed by closeSegment before owner release.''')
s=one(s,'            runSegment(ctx,1);recover();runSegment(ctx,2);\n            check(!turnoverKind.isEmpty()&&sameNetwork(ctx),"actual source turnover not witnessed");',
'''            check(java.util.Arrays.asList("USER","VISIBILITY","RISK_CHANGE").contains(stopCase),"exact test case");
            runSegment(ctx,1);
            check(cancelledPane!=null&&!claimed&&provider==null&&privateChannel==null&&sameNetwork(ctx),"actual cancellation clean");
            // Hold beyond original 5-minute quiet period. No manual click,
            // no recovery scheduled, and no automatic restart allowed.
            JSONObject waitStart=point();long until=waitStart.getLong("elapsed")+305000L;
            while(SystemClock.elapsedRealtime()<until){
                check(!((AtomicBoolean)field(cls,"OWNER").get(null)).get()&&!nativeActive.getAsBoolean()&&
                    field(cls,"pendingRollingRecovery").get(cancelledPane)==null&&!field(cls,"rollingRunning").getBoolean(cancelledPane),
                    "original cancellation automatically restarted");
                Thread.sleep(250L);
            }
            global(new JSONObject().put("event","no_automatic_restart").put("kind",stopCase).put("start",waitStart).put("point",point())
                .put("owner",false).put("native_active",false).put("pending_recovery",false).put("ready",false).put("publish",false));''')
ins.write_text(s)
