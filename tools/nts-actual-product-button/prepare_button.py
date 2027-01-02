"""Disposable original pane button/poll routing only. No normal repo runtime edits."""
import hashlib,pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
assert hashlib.sha256(p.read_bytes()).hexdigest()=='717603204287b4ac66293dc14c32b31ead666e81d7ed565a2b80c3319018cff9'
field='    private volatile int generation;\n'
hook='''    // Disposable test route, installed only by isolated native instrumentation.
    // No public JavaScript entry point or default callback.
    interface ButtonResearch {
        boolean run(int id,int run,String selectedRisk,java.util.function.BooleanSupplier active)throws Exception;
        void finished(boolean clean);
    }
    private ButtonResearch buttonResearch;
'''
assert s.count(field)==1;s=s.replace(field,field+hook)
anchor='''        if(historicalRecovery)send("window.markClosedRecovery?.("+run+")");
        try{
            pool.execute(()->{
'''
assert s.count(anchor)==1
branch='''        if(dualMode&&buttonResearch!=null){
            // All original poll gates, global claim, generation/job, selected
            // risk profile, and display invalidation have already executed.
            final ButtonResearch research=buttonResearch;
            final java.util.function.BooleanSupplier active=()->id==generation&&run==job&&
                rollingRunning&&rollingDual&&selectedRisk.equals(riskDraft)&&OWNER.get()&&
                isAttachedToWindow()&&getWindowVisibility()==VISIBLE;
            try{pool.execute(()->{
                boolean clean=false;
                try{if(active.getAsBoolean())clean=research.run(id,run,selectedRisk,active);}
                catch(Exception e){android.util.Log.e("BTCButtonResearch","isolated callback refused",e);}
                finally{
                    // Failure to verify old source/worker cleanup deliberately
                    // holds the original owner until disposable process exits.
                    markRollingEnd(SystemClock.elapsedRealtime());
                    if(clean)OWNER.set(false);
                    final boolean released=clean&&!OWNER.get();
                    ui.post(()->{if(id==generation&&run==job&&web!=null){
                        rollingRunning=false;send("window.endRollingRun?.("+run+")");
                        status.setText("隔离研究结束；实时结果失效，不发布策略。");enable(ready);
                    }});
                    research.finished(released);
                }
            });}catch(RuntimeException e){rollingRunning=false;closeLive();send("window.cancelClosedFeed?.()");enable(ready);
                status.setText("隔离核验未能启动；不发布策略。");research.finished(false);}
            return;
        }
'''
s=s.replace(anchor,anchor.replace('        try{\n',branch+'        try{\n',1));p.write_text(s)
