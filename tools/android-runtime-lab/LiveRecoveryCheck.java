import expo.modules.btclocalanalysis.ClosedPairPolicy;
import expo.modules.btclocalanalysis.FormingVolumeStop;
import expo.modules.btclocalanalysis.LiveRecoveryWindow;
import expo.modules.btclocalanalysis.LiveFrameBuffer;
public final class LiveRecoveryCheck {
    static final long WALL=1766649602000L;
    static final String FAILURE="第 666 条WebSocket消息提前阻断 · 1h 同一未收盘K线成交量倒退";
    static int checks;
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);checks++;}
    static LiveRecoveryWindow plan(int n){return LiveRecoveryWindow.plan(false,false,true,false,100000L,n,FAILURE);}
    static final class Clock implements ClosedPairPolicy.Clock {
        long elapsed;
        public long wall(){return WALL+elapsed;}
        public long elapsed(){return elapsed;}
        public void sleep(long duration){elapsed+=duration;}
    }
    public static void main(String[] args)throws Exception{
        for(int consumed=0;consumed<=21;consumed++){
            var x=plan(consumed);
            check(x!=null&&x.notBefore==400000L&&x.firstAttempts==consumed&&x.firstFailure.equals(FAILURE),"wait begins at completion");
            check(!x.take(399999,true,0,0),"no early retry");
            check(!x.take(400000,true,0,0),"early stale callback cannot revive");
            x=plan(consumed);check(x.take(400000,true,0,0),"exact boundary");
            check(!x.take(400001,true,0,0),"single-use");
            x=plan(consumed);check(x.take(430000,true,0,0),"bounded callback delay");
            x=plan(consumed);check(!x.take(430001,true,0,0),"late callback expires");
            x=plan(consumed);check(!x.take(400000,false,0,0),"background or generation mismatch");
            x=plan(consumed);x.cancel();check(!x.take(400000,true,0,0),"user cancellation");
            x=plan(consumed);check(!x.take(400000,true,1,0),"rate cooldown");
            x=plan(consumed);check(!x.take(400000,true,0,1),"quota cooldown");
        }
        check(LiveRecoveryWindow.plan(true,false,true,false,0,19,FAILURE)==null,"no third attempt");
        check(LiveRecoveryWindow.plan(false,true,true,false,0,19,FAILURE)==null,"no private-profile automatic attempt");
        check(LiveRecoveryWindow.plan(false,false,false,false,0,19,FAILURE)==null,"no generic or rate error retry");
        check(LiveRecoveryWindow.plan(false,false,true,true,0,19,FAILURE)==null,"never retry captured evidence");
        check(LiveRecoveryWindow.plan(false,false,true,false,-1,19,FAILURE)==null,"bad monotonic");
        check(LiveRecoveryWindow.plan(false,false,true,false,Long.MAX_VALUE,19,FAILURE)==null,"saturated monotonic");
        check(plan(-1)==null&&plan(22)==null,"unexpected count rejected");
        // Risk cancellation used to display "endpoint · 读取已取消", which
        // the native finalizer did not recognize as a transport cancellation.
        // Exercise each actual risk-reader position and its typed cause.
        for(String meta:new String[]{"contracts","premiumIndex","fundingRate"}){
            Clock riskClock=new Clock();FormingVolumeStop riskStop=new FormingVolumeStop();
            ClosedPairPolicy riskSampler=new ClosedPairPolicy(riskClock,95000L);
            int[] reads={0};
            var stopped=riskSampler.readOne(meta,(p,e)->{
                reads[0]++;
                long b=Math.floorDiv(riskClock.wall(),3600000L)*3600000L;
                riskStop.observe("1h",b,"10",riskClock.wall(),665);
                riskStop.observe("1h",b,"9",riskClock.wall(),666);
                return 1;
            },()->riskStop.failure()==null);
            check(stopped.reason==ClosedPairPolicy.Reason.CANCELLED&&stopped.pages.isEmpty()&&reads[0]==1,"in-flight "+meta+" discarded");
            String named=meta+" · "+stopped.reason.label;
            check(!LiveRecoveryWindow.shouldPreferTransportFailure(named,false,null),"named failure without typed evidence not inferred");
            check(LiveRecoveryWindow.shouldPreferTransportFailure(named,false,stopped.reason),"typed "+meta+" cancellation recognizes transport cause");
            String cause=riskStop.failure();
            check(LiveRecoveryWindow.plan(false,false,true,false,riskClock.elapsed(),reads[0],cause)!=null,"one-shot recovery allowed for known cause");
            check(!LiveRecoveryWindow.shouldPreferTransportFailure(named,true,stopped.reason),"complete evidence cannot be replaced");
            for(ClosedPairPolicy.Reason error:ClosedPairPolicy.Reason.values()){
                if(error!=ClosedPairPolicy.Reason.CANCELLED)
                    check(!LiveRecoveryWindow.shouldPreferTransportFailure(meta+" · "+error.label,false,error),"specific "+meta+" "+error+" preserved");
            }
            check(riskSampler.readOne("next",(p,e)->++reads[0],()->riskStop.failure()==null).pages.isEmpty()&&reads[0]==1,"no further request after regression");
        }
        for(String fallback:new String[]{"实时连接或证据未就绪","九频道或心跳未确认","实时会话中断或采集超时","读取已取消","初始实时会话已失效"}){
            check(LiveRecoveryWindow.shouldPreferTransportFailure(fallback,false,null),"original fallback retained");
            check(!LiveRecoveryWindow.shouldPreferTransportFailure(fallback,true,null),"captured fallback unchanged");
            check(!LiveRecoveryWindow.shouldPreferTransportFailure(fallback,false,ClosedPairPolicy.Reason.RATE_LIMIT),"typed limit outranks fallback text");
        }
        check(!LiveRecoveryWindow.shouldPreferTransportFailure("独立回放拒绝",false,null),"specific original parser failure preserved");
        // Integrate the original sampler, fail the first session after its
        // 7th request, and verify no further request until a clean full attempt.
        Clock clock=new Clock();FormingVolumeStop invalid=new FormingVolumeStop();
        LiveFrameBuffer old=new LiveFrameBuffer();long sid=old.begin(clock.wall(),clock.elapsed());
        int[] calls={0};long[] prior={-3500L};
        ClosedPairPolicy first=new ClosedPairPolicy(clock,95000L);
        String[] periods={"1w","1d","4h","1h","30m","15m","5m","1m"};
        long[] step={604800000L,86400000L,14400000L,3600000L,1800000L,900000L,300000L,60000L};
        for(int i=0;i<periods.length;i++){
            long off=i==0?345600000L:0L;
            var r=first.read(periods[i],step[i],off,(p,end)->{
                check(clock.elapsed()-prior[0]>=3500L,"same spacing");prior[0]=clock.elapsed();
                calls[0]++;
                if(calls[0]==7){
                    long b=Math.floorDiv(clock.wall(),3600000L)*3600000L;
                    invalid.observe("1h",b,"10",clock.wall(),665);
                    invalid.observe("1h",b,"9",clock.wall(),666);
                    old.invalidate(sid);
                }
                return calls[0];
            },()->invalid.failure()==null);
            if(r.reason!=null){check(r.pages.isEmpty()&&r.reason==ClosedPairPolicy.Reason.CANCELLED,"failed pair discarded");break;}
        }
        check(calls[0]==7&&first.attempts()==7&&old.snapshot(sid,clock.wall(),clock.elapsed())==null,"old recording irrevocably gone");
        var denied=first.readOne("contracts",(p,e)->++calls[0],()->invalid.failure()==null);
        check(denied.pages.isEmpty()&&calls[0]==7,"no residual calls");
        long finished=clock.elapsed();var next=LiveRecoveryWindow.plan(false,false,true,false,finished,7,FAILURE,invalid.regression());
        String firstReceipt=next.firstDiagnostic();
        check(next.firstRegression==invalid.regression()&&firstReceipt.contains("v=10")&&firstReceipt.contains("v=9"),"first diagnostic retained independently from invalid buffer");
        check(plan(0).firstDiagnostic().isEmpty(),"absent diagnostic never invented");
        check(LiveRecoveryWindow.plan(true,false,true,false,finished,7,FAILURE,invalid.regression())==null,"diagnostic never admits a third attempt");
        check(LiveRecoveryWindow.plan(false,true,true,false,finished,7,FAILURE,invalid.regression())==null,"diagnostic never bypasses private-profile block");
        check(LiveRecoveryWindow.plan(false,false,false,false,finished,7,FAILURE,invalid.regression())==null,"diagnostic never replaces typed cause");
        check(LiveRecoveryWindow.plan(false,false,true,true,finished,7,FAILURE,invalid.regression())==null,"diagnostic never bypasses captured guard");
        clock.sleep(LiveRecoveryWindow.QUIET_MS);
        check(next.take(clock.elapsed(),true,0,0)&&calls[0]==7,"five minutes zero new requests");
        check(ClosedPairPolicy.awaitLiveWindow(clock,()->true),"original safe boundary");
        long newStart=clock.elapsed();
        ClosedPairPolicy second=new ClosedPairPolicy(clock,newStart+ClosedPairPolicy.LIVE_BUDGET_MS);
        LiveFrameBuffer fresh=new LiveFrameBuffer();long newId=fresh.begin(clock.wall(),clock.elapsed());
        check(fresh.snapshot(newId,clock.wall(),clock.elapsed()).frames.isEmpty(),"new object and empty buffer");
        FormingVolumeStop clean=new FormingVolumeStop();
        check(clean.regression()==null&&next.firstDiagnostic().equals(firstReceipt),"new session is independent, old receipt display only");
        for(int i=0;i<periods.length;i++){
            if(i==7)for(String meta:new String[]{"contracts","premiumIndex","fundingRate"}){
                var r=second.readOne(meta,(p,e)->{check(clock.elapsed()-prior[0]>=3500L,"same metadata spacing");prior[0]=clock.elapsed();return ++calls[0];},()->clean.failure()==null);
                check(r.reason==null&&r.pages.size()==1,"new independent metadata");
            }
            var r=second.read(periods[i],step[i],i==0?345600000L:0L,(p,end)->{
                check(clock.elapsed()-prior[0]>=3500L,"same fresh spacing");prior[0]=clock.elapsed();return ++calls[0];
            },()->clean.failure()==null);
            check(r.reason==null&&r.pages.size()==2&&r.pages.get(0)>7,"new independent pair "+periods[i]);
        }
        check(second.attempts()==19&&calls[0]==26&&clock.elapsed()-newStart<95000L,"full clean 19 new calls, unchanged 95s");
        check(!next.take(clock.elapsed(),true,0,0),"no further attempt");
        check(next.firstDiagnostic().equals(firstReceipt)&&clean.regression()==null,"previous receipt remains display-only after second completion");
        System.out.println("One-shot recovery policy: "+checks+" synthetic assertions passed; all original sampling checks retained.");
    }
}
