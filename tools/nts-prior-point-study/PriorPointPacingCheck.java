package expo.modules.btclocalanalysis;
/** Synthetic native clock only. No exchange requests or actual receipt changes. */
public final class PriorPointPacingCheck {
 static final class Clock implements ClosedPairPolicy.Clock {
  long w=1800000000000L,e=100000L;
  public long wall(){return w;} public long elapsed(){return e;} public void sleep(long x){w+=x;e+=x;}
 }
 static void check(boolean x){if(!x)throw new AssertionError();}
 static void run(long width)throws Exception{
  Clock c=new Clock();long until=c.elapsed()+95000L;
  RollingRequestPacer p=new RollingRequestPacer(c,width);
  long prev=-1,received=-1;
  for(int i=0;i<19;i++){
   var call=p.call(until,()->true);var a=call.begin();
   if(i>0){
    check(a.elapsed()-prev>=3500+width);
    check(a.elapsed()-received>width);
    // Worst adversarial offset changes anywhere inside enclosing width.
    long firstUpper=prev+width,secondLower=a.elapsed();
    check(secondLower-firstUpper>=3500);
    check(secondLower-(received+width)>0);
   }
   prev=a.elapsed();c.sleep(300L);received=c.elapsed();call.received(a,c.wall(),c.elapsed());
  }
  check(c.elapsed()<until);
  // Same quota-independent pacer continues across refresh; no new stamp
  // can be issued by an expired or cancelled original call.
  try{p.call(c.elapsed()+1000L,()->true).begin();throw new AssertionError();}
  catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.DEADLINE);}
  try{p.call(c.elapsed()+95000L,()->false).begin();throw new AssertionError();}
  catch(ClosedPairPolicy.Failure f){check(f.reason==ClosedPairPolicy.Reason.CANCELLED);}
 }
 public static void main(String[] args)throws Exception{
  for(long w:new long[]{1L,40L,130L,144L,300L})run(w);
  Clock c=new Clock();var p=new RollingRequestPacer(c,300L);long due=c.elapsed()+95000;
  var call=p.call(due,()->true);var a=call.begin();c.sleep(3700);call.received(a,c.wall(),c.elapsed());
  var b=p.call(due,()->true).begin();check(b.elapsed()-a.elapsed()==4001L);
  try{new RollingRequestPacer(c,301L);throw new AssertionError();}catch(IllegalArgumentException expected){}
  System.out.println("5 widths, 95s/19, adversarial endpoint pace/order, response-after-start reserve, deadline/cancel and cap passed (synthetic clock).");
 }
}
