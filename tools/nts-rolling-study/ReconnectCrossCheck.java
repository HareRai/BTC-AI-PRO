package expo.modules.btclocalanalysis;
public class ReconnectCrossCheck {
 static void check(boolean v){if(!v)throw new IllegalStateException("original policy mismatch");}
 public static void main(String[] a){
  long now=1186100L;
  RollingReconnectPolicy.Plan p=RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.WIRE_ENDED,0,now,0,0);
  check(p!=null&&p.notBefore==1486100L&&p.attempt==1);
  check(p.take(1486200L,true,0,0));check(!p.take(1486201L,true,0,0));
  p=RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.WIRE_ENDED,0,now,0,0);
  check(!p.take(1496101L,true,0,0));
  p=RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.NETWORK,0,now,0,0);
  check(p!=null&&!p.take(1486200L,true,0,1));
  check(RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.TERMINAL,0,now,0,0)==null);
  check(RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.NETWORK,3,now,0,0)==null);
  check(RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.NETWORK,0,now,1800001L,0)==null);
  p=RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.NETWORK,1,now,0,800000L);
  check(p!=null&&p.notBefore==now+800000L&&p.attempt==2);
  System.out.println("Original Java policy cross-check: 9 synthetic assertions PASS, no actual network.");
 }
}
