"""Exact candidate only: ordinary ports retain original behavior. Native
withheld frozen take cannot commit a minute when owner/current proof is lost."""
import pathlib,hashlib,sys
c,n=map(pathlib.Path,sys.argv[1:])
def check(p,h):
    s=p.read_bytes();assert hashlib.sha256(s).hexdigest()==h,p;return s.decode()
def one(s,a,b):
    assert s.count(a)==1,a;return s.replace(a,b)
s=check(c,'d499f1e43114bac04524ceeece088d8ba25b6c3b92d7c279d7d11faf1a9f7113')
s=one(s,'''        default void completed(Decision decision,RollingFrameBuffer.Batch batch,
                               RollingFrameBuffer.Receipt receipt,long deadline){}''','''        default void completed(Decision decision,RollingFrameBuffer.Batch batch,
                               RollingFrameBuffer.Receipt receipt,long deadline){}
        default boolean tryComplete(Decision decision,RollingFrameBuffer.Batch batch,
                                    RollingFrameBuffer.Receipt receipt,long deadline){
            completed(decision,batch,receipt,deadline);
            return true;
        }''')
s=one(s,'''                            if(decision!=Decision.INCOMPLETE){
                                evaluatedMinute=minute;
                                port.completed(decision,batch,ack,decisionDeadline);
                            }
                            state=switch(decision){
                                case INCOMPLETE->"incomplete";
                                case WITHHELD->"observed";
                                case CANDIDATE->"candidate";
                            };''','''                            boolean completedAccepted=decision==Decision.INCOMPLETE||
                                port.tryComplete(decision,batch,ack,decisionDeadline);
                            if(completedAccepted){
                                if(decision!=Decision.INCOMPLETE)evaluatedMinute=minute;
                                state=switch(decision){
                                    case INCOMPLETE->"incomplete";
                                    case WITHHELD->"observed";
                                    case CANDIDATE->"candidate";
                                };
                            }else{
                                // The native completion may have lost freshness
                                // after a genuine one-use frozen take. Do not
                                // claim completion or suppress a fresh retry.
                                current=false;state="checking";action="finalize_COMPLETION_STALE";
                            }''')
rh=hashlib.sha256(n.read_bytes()).hexdigest()
assert rh in ('4b596a8e6c3f53543e6da5fa4605a20f8fc20b23ac8fd977b6285eca38e8f942','22ee1447a9f7a097d91d4714a2f6c1fda6192f30a697f478c35983cb216dffb9')
r=check(n,rh)
recorded=rh.startswith('22ee')
r=one(r,'public void completed(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long deadline){','public boolean tryComplete(RollingForegroundController.Decision d,RollingFrameBuffer.Batch b,RollingFrameBuffer.Receipt a,long deadline){')
r=one(r,'need(minute>lastDecision,"duplicate or reversed actual minute");lastDecision=minute;decisionCount++;','need(minute>lastDecision,"duplicate or reversed actual minute");')
assert r.count('if(!fresh.getAsBoolean())return;')==2
r=r.replace('if(!fresh.getAsBoolean())return;','if(!fresh.getAsBoolean())return false;')
if recorded:
    r=one(r,'                lease.completed(minute);auditedMinutes.add(minute);','                lastDecision=minute;decisionCount++;\n                lease.completed(minute);auditedMinutes.add(minute);')
    r=one(r,'catch(Exception refused){throw new IllegalStateException("normal completed audit refused");}','catch(Exception refused){throw new IllegalStateException("normal completed audit refused");}\n                return true;')
else:
    r=one(r,'                lease.completed(minute);','                lastDecision=minute;decisionCount++;\n                lease.completed(minute);\n                return true;')
c.write_text(s);n.write_text(r)
