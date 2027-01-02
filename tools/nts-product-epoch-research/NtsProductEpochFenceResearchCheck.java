package expo.modules.btclocalanalysis;
import java.util.concurrent.atomic.AtomicInteger;

public final class NtsProductEpochFenceResearchCheck {
 static int assertions;
 static void need(boolean x,String label){assertions++;if(!x)throw new AssertionError(label);}
 static final class State {
  final NtsProductEpochFenceResearch f=new NtsProductEpochFenceResearch();
  final Object owner=new Object(),s=new Object(),w=new Object(),p=new Object(),batch=new Object(),ack=new Object(),proof=new Object();
  final NtsProductEpochFenceResearch.Epoch e=f.begin(owner,1,1,1,true);
  State(){need(f.bind(e,s,w,p),"bind");}
  NtsProductEpochFenceResearch.Current c(){return f.record(e,1,batch,ack,proof,true);}
  NtsProductEpochFenceResearch.Teardown revoke(NtsProductEpochFenceResearch.Stop why){return f.revoke(e,why);}
 }
 public static void main(String[] args){
  State a=new State();var c=a.c();
  need(a.f.exact(c,a.e,a.batch,a.ack,a.proof),"exact receipt");
  need(!a.f.exact(c,a.e,new Object(),a.ack,a.proof),"wrong batch");
  need(!a.f.owns(a.e,a.owner,1,1,2,a.s,a.w,a.p),"changed risk revision");
  need(a.f.record(a.e,1,a.batch,a.ack,a.proof,true)==null&&!a.f.isCurrent(c),"duplicate current generation invalidates");
  need(a.f.record(a.e,2,a.batch,a.ack,a.proof,false)==null&&!a.f.isCurrent(c),"withhold invalidates");
  var c2=a.f.record(a.e,3,a.batch,a.ack,a.proof,true);
  var t=a.revoke(NtsProductEpochFenceResearch.Stop.SOURCE_CAP);
  need(!a.f.guard(c2,()->true),"cap revokes immediately");
  need(NtsProductEpochFenceResearch.wirePlan(t,true,true,0,1000,0,0)==null,"cap not wire");
  need(a.f.begin(a.owner,2,2,2,true)==null,"old resources not joined");
  need(!a.f.release(t,a.s,a.w,a.p,true,true,true,false,true),"REST join required");
  need(!a.f.release(t,a.s,a.w,a.p,true,true,true,true,false),"UI clear required");
  need(!a.f.release(t,new Object(),a.w,a.p,true,true,true,true,true),"exact teardown identity");
  need(a.f.release(t,a.s,a.w,a.p,true,true,true,true,true),"complete teardown");
  var e2=a.f.begin(a.owner,2,2,2,true);need(e2!=null&&e2!=a.e,"new epoch");
  need(a.f.bind(e2,new Object(),new Object(),new Object()),"new resources");
  var fresh=a.f.record(e2,1,new Object(),new Object(),new Object(),true);
  need(a.f.record(a.e,100,a.batch,a.ack,a.proof,true)==null&&a.f.isCurrent(fresh),"old callback inert");
  need(!a.f.release(t,a.s,a.w,a.p,true,true,true,true,true),"old teardown inert");
  for(var reason:new NtsProductEpochFenceResearch.Stop[]{NtsProductEpochFenceResearch.Stop.AUTH_FAULT,NtsProductEpochFenceResearch.Stop.VISIBILITY,NtsProductEpochFenceResearch.Stop.RISK_CHANGE,NtsProductEpochFenceResearch.Stop.USER}){
   State x=new State();var old=x.c();var close=x.revoke(reason);need(!x.f.guard(old,()->true),"stop invalidates");
   need(NtsProductEpochFenceResearch.wirePlan(close,true,true,0,1000,0,0)==null,"not wire");
  }
  State b=new State();var wire=b.revoke(NtsProductEpochFenceResearch.Stop.WIRE_ENDED);
  need(NtsProductEpochFenceResearch.wirePlan(wire,false,true,0,1000,0,0)==null,"genuine native loss required");
  need(NtsProductEpochFenceResearch.wirePlan(wire,true,true,0,1000,0,0)==null,"no plan before exact joins");
  need(b.f.release(wire,b.s,b.w,b.p,true,true,true,true,true),"wire exact release");
  need(NtsProductEpochFenceResearch.wirePlan(wire,true,false,0,1000,0,0)==null,"original global owner must release");
  var plan=NtsProductEpochFenceResearch.wirePlan(wire,true,true,0,1000,0,0);
  need(NtsProductEpochFenceResearch.wirePlan(wire,true,true,0,1000,0,0)==null,"single original plan");
  need(plan.notBefore==301000L,"original 5min quiet");
  need(!plan.take(300999L,true,0,0),"early retry denied");
  State z=new State();var q=z.c();
  var result=NtsDualRollbackCoordinatorResearch.run(z.f,q,()->true,f->f.getAsBoolean()?NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED:NtsDualRollbackCoordinatorResearch.Outcome.STALE,
      f->f.getAsBoolean()?NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED:NtsDualRollbackCoordinatorResearch.Outcome.STALE);
  need(result==NtsDualRollbackCoordinatorResearch.Verdict.MATCHED_REHEARSAL,"both synthetic dry-run accepted");
  AtomicInteger second=new AtomicInteger();State d=new State();var dc=d.c();
  var raced=NtsDualRollbackCoordinatorResearch.run(d.f,dc,()->true,f->{need(f.getAsBoolean(),"first original guard");d.revoke(NtsProductEpochFenceResearch.Stop.VISIBILITY);return NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED;},
      f->{second.incrementAndGet();return NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED;});
  need(raced==NtsDualRollbackCoordinatorResearch.Verdict.STALE&&second.get()==0,"revoke between dry-runs");
  State j=new State();var jc=j.c();
  var partial=NtsDualRollbackCoordinatorResearch.run(j.f,jc,()->true,f->NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED,f->{j.revoke(NtsProductEpochFenceResearch.Stop.RISK_CHANGE);return NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED;});
  need(partial==NtsDualRollbackCoordinatorResearch.Verdict.STALE,"revoke during second dry-run");
  State k=new State();var kc=k.c();
  var denied=NtsDualRollbackCoordinatorResearch.run(k.f,kc,()->true,f->NtsDualRollbackCoordinatorResearch.Outcome.ACCEPTED,f->NtsDualRollbackCoordinatorResearch.Outcome.DENIED);
  need(denied==NtsDualRollbackCoordinatorResearch.Verdict.WITHHELD,"one original denial");
  State m=new State();var mc=m.c();
  need(!m.f.guard(mc,()->{m.revoke(NtsProductEpochFenceResearch.Stop.AUTH_FAULT);return true;}),"fresh proof races revoke");
  State n=new State();var nc=n.c();need(!n.f.guard(nc,()->{throw new IllegalStateException();}),"proof throw fail closed");
  var start=new NtsProductEpochFenceResearch();var owner=new Object();var e=start.begin(owner,1,1,1,true);var source=new Object();
  need(start.remember(e,source,null,null),"partial source registered");
  need(!start.remember(e,new Object(),null,null),"partial source cannot be replaced");
  var stop=start.revoke(e,NtsProductEpochFenceResearch.Stop.USER);
  need(!start.release(stop,null,null,null,true,true,true,true,true),"partial source exact join required");
  need(start.release(stop,source,null,null,true,true,true,true,true),"partial startup teardown");
  System.out.println("Synthetic lifecycle and dual rollback sequencing: "+assertions+" assertions pass; no actual SQLite/Android or publication.");
 }
}
