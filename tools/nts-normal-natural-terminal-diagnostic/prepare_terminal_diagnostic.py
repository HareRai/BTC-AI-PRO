"""Test-only passive terminal detail overlay on the exact previously staged recorder.
Never changes active checks, source qualification, worker deadline, or result."""
import hashlib,pathlib,sys
ORIGINAL='8dfa3c14b02e610dd7b8cd3bd24d40a1340392f48f1eecbb2e7e2010734f7c46'
def apply(raw):
    assert hashlib.sha256(raw).hexdigest()==ORIGINAL, 'exact staged candidate required'
    s=raw.decode()
    def once(a,b):
        nonlocal s
        assert s.count(a)==1, a
        s=s.replace(a,b)
    once('    private int steps;','''    private int steps;
    // Isolated diagnostics only: no clock/source/strategy decisions depend on these.
    private String diagnosticRequestMode="none";
    private long diagnosticRequestStart=-1L,diagnosticRequestDeadline=-1L;
    private boolean diagnosticRequestReturned=false;''')
    once('        End result=End.TERMINAL;','        End result=End.TERMINAL;\n        Exception terminalException=null;')
    once('            catch(Exception failure){\n                if(!lease.active())','            catch(Exception failure){\n                terminalException=failure;\n                if(!lease.active())')
    once('            try{audit.record(new JSONObject().put("event","rolling_end").put("kind",result.name())','            try{JSONObject endRecord=new JSONObject().put("event","rolling_end").put("kind",result.name())')
    once('                .put("ready",false).put("publish",false));}\n            catch(Exception refused){/* independent replay will reject missing terminal record */}', '''                .put("ready",false).put("publish",false);
                if(result==End.TERMINAL){
                    try{endRecord.put("terminalDiagnostic",x.terminalDiagnostic(terminalException));}
                    catch(Exception diagnosticFailure){endRecord.put("terminalDiagnosticUnavailable",true);}
                }
                audit.record(endRecord);}
            catch(Exception refused){/* independent replay will reject missing terminal record */}''')
    # Known constant strings only. No raw exception or untrusted message ever leaves the process.
    once('    private End endCause(){','''    private static String diagnosticCode(String message){
        if(message==null)return "NONE";
        switch(message){
            case "rolling worker receipt":case "rolling acknowledgement":
            case "empty public refresh":case "public refresh unavailable":case "rolling decision receipt":
            case "fixed batch cutoff":case "native source refused fixed rolling proof":
            case "native callback or reference revoked":case "native worker response deadline":
            case "original research deadline or owner":case "private worker response refused":
            case "native private worker channel refused":case "prior calibration refresh refused":
            case "exact native prior proof binding refused":case "exact native as-of prior callback arithmetic refused":
            case "exact worker receipt mismatch":case "exact native sequence":
            case "exact owner dispatch":case "actual native original worker prior/callback mapping mismatch":
            case "conditional reference available":case "fixed reference escaped or raw point refused":
            case "network revoked":case "network lost":case "network generation changed":
            case "network capability revoked":case "network interface changed":case "owner revoked":
                return message;
            default:return "UNCLASSIFIED";
        }
    }
    private JSONObject terminalDiagnostic(Exception failure)throws Exception{
        JSONArray causes=new JSONArray();
        Throwable t=failure;
        for(int i=0;i<3&&t!=null;i++,t=t.getCause()){
            JSONObject cause=new JSONObject().put("type",t.getClass().getSimpleName())
                .put("code",diagnosticCode(t.getMessage()));
            StackTraceElement[] stack=t.getStackTrace();
            if(stack.length>0&&stack[0].getClassName().startsWith("expo.modules.btclocalanalysis."))
                cause.put("site",stack[0].getClassName()+"."+stack[0].getMethodName()).put("line",stack[0].getLineNumber());
            causes.put(cause);
        }
        JSONObject out=new JSONObject().put("causes",causes).put("failureElapsed",h.clock.elapsed())
            .put("requestMode",diagnosticRequestMode).put("requestStart",diagnosticRequestStart)
            .put("requestDeadline",diagnosticRequestDeadline).put("requestReturned",diagnosticRequestReturned)
            .put("serial",serial).put("leaseActive",lease.active()).put("handoffActive",h.active.getAsBoolean())
            .put("sourceCode",diagnosticCode(h.source.reason())).put("rateDenied",rateDenied)
            .put("decisionCount",decisionCount).put("networkEnded",h.transport.networkEnded())
            .put("timingFault",h.transport.timingFailure()!=null).put("volumeFault",h.transport.volumeRegression());
        if(mostRecent!=null)out.put("lastBatchElapsed",mostRecent.elapsed).put("lastBatchNext",mostRecent.next());
        return out;
    }
    private End endCause(){''')
    once('        need(active()&&h.clock.elapsed()<deadline,"original research deadline or owner");','''        diagnosticRequestMode=mode;diagnosticRequestStart=h.clock.elapsed();
        diagnosticRequestDeadline=deadline;diagnosticRequestReturned=false;
        need(active()&&h.clock.elapsed()<deadline,"original research deadline or owner");''')
    once('        return response;\n    }\n    private void calibrate()', '        diagnosticRequestReturned=true;\n        return response;\n    }\n    private void calibrate()')
    return s.encode()
if __name__=='__main__':
    p=pathlib.Path(sys.argv[1]); out=apply(p.read_bytes()); p.write_bytes(out); print(hashlib.sha256(out).hexdigest())
