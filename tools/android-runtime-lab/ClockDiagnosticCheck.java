package expo.modules.btclocalanalysis;

import java.util.*;
import java.util.concurrent.atomic.*;
public final class ClockDiagnosticCheck {
    private static final long EPOCH=1798446900000L;
    static final class FakeClock implements ClockDiagnosticPolicy.Clock{
        long now=1000;public long elapsed(){return now;}public void sleep(long delta){if(delta<0)throw new AssertionError("negative sleep");now+=delta;}
    }
    static int assertions;static void require(boolean yes){assertions++;if(!yes)throw new AssertionError();}
    static ClockEvidence.Sample sample(FakeClock c,long lag,long rtt){
        long a=c.now; c.now+=rtt;
        return new ClockEvidence.Sample(EPOCH+a,EPOCH+c.now,a,c.now,EPOCH+a+rtt/2+lag);
    }
    public static void main(String[] args)throws Exception{
        String future="实时准入未通过：实时行情未就绪 · 逐笔成交时间比采集时间晚 709 毫秒，禁止使用未来报价\n仅为本次采集证据；真实策略发布未开放。";
        require(ClockDiagnosticPolicy.eligible(future,true,false));
        require(!ClockDiagnosticPolicy.eligible(future,false,false));
        require(!ClockDiagnosticPolicy.eligible(future,true,true));
        require(!ClockDiagnosticPolicy.eligible("成交量倒退",true,false));
        require(!ClockDiagnosticPolicy.eligible(future.replace("709","0"),true,false));
        require(!ClockDiagnosticPolicy.eligible(future.replace("709","12345"),true,false));
        require(!ClockDiagnosticPolicy.eligible(future.replace("709","5001"),true,false));
        require(!ClockDiagnosticPolicy.eligible("非受信文本 "+future,true,false));
        require(ClockDiagnosticPolicy.freshResponse(200,false,List.of()));
        require(ClockDiagnosticPolicy.freshResponse(200,false,List.of("0")));
        require(!ClockDiagnosticPolicy.freshResponse(200,true,List.of("0")));
        require(!ClockDiagnosticPolicy.freshResponse(302,false,List.of()));
        require(!ClockDiagnosticPolicy.freshResponse(200,false,List.of("2","0")));
        require(!ClockDiagnosticPolicy.freshResponse(200,false,List.of("unknown")));
        require(ClockDiagnosticPolicy.validTime(0,EPOCH));
        require(!ClockDiagnosticPolicy.validTime("0",EPOCH));
        require(!ClockDiagnosticPolicy.validTime(0,0L));
        require(!ClockDiagnosticPolicy.validTime(0,(double)EPOCH));
        FakeClock c=new FakeClock();List<Long> calls=new ArrayList<>();
        var result=ClockDiagnosticPolicy.collect(c,deadline->{
            calls.add(c.now);require(deadline>c.now);return sample(c,864,calls.size()==1?1000:230);
        },()->true,()->true,c.now+3500,EPOCH+1000,1000);
        require(result.completed==5&&result.interval!=null&&result.interval.lower==747&&result.interval.upper==981);
        require(calls.get(0)==4500);
        for(int i=1;i<calls.size();i++)require(calls.get(i)-calls.get(i-1)>=3500);
        require(result.receipt().contains("不放行"));
        FakeClock cancel=new FakeClock();AtomicBoolean keep=new AtomicBoolean(true);AtomicInteger count=new AtomicInteger();
        var stopped=ClockDiagnosticPolicy.collect(cancel,deadline->{count.incrementAndGet();keep.set(false);return sample(cancel,0,100);},keep::get,()->true,cancel.now,EPOCH+1000,1000);
        require(count.get()==1&&stopped.interval==null&&stopped.state.equals("已取消"));
        FakeClock blocked=new FakeClock();AtomicInteger calls2=new AtomicInteger();
        var quota=ClockDiagnosticPolicy.collect(blocked,d->{calls2.incrementAndGet();return sample(blocked,0,100);},()->true,()->false,blocked.now,EPOCH+1000,1000);
        require(calls2.get()==0&&quota.interval==null);
        FakeClock lost=new FakeClock();AtomicBoolean quotaOk=new AtomicBoolean(true);
        var halted=ClockDiagnosticPolicy.collect(lost,d->{quotaOk.set(false);return sample(lost,0,100);},()->true,quotaOk::get,lost.now,EPOCH+1000,1000);
        require(halted.completed==1&&halted.interval==null);
        FakeClock slow=new FakeClock();AtomicInteger nc=new AtomicInteger();
        var limits=ClockDiagnosticPolicy.collect(slow,d->{nc.incrementAndGet();return sample(slow,0,Math.min(7900,d-slow.now));},()->true,()->true,slow.now,EPOCH+1000,1000);
        require(limits.interval==null&&nc.get()<5&&slow.now<=31000);
        FakeClock error=new FakeClock();AtomicInteger ne=new AtomicInteger();
        try{ClockDiagnosticPolicy.collect(error,d->{ne.incrementAndGet();throw new java.io.IOException("test");},()->true,()->true,error.now,EPOCH+1000,1000);throw new AssertionError();}
        catch(java.io.IOException e){require(ne.get()==1);}
        FakeClock jump=new FakeClock();AtomicInteger nj=new AtomicInteger();
        var inconsistent=ClockDiagnosticPolicy.collect(jump,d->{int i=nj.incrementAndGet();return sample(jump,i==3?999:0,100);},()->true,()->true,jump.now,EPOCH+1000,1000);
        require(inconsistent.interval==null);
        FakeClock huge=new FakeClock();
        require(ClockDiagnosticPolicy.collect(huge,d->sample(huge,6000,100),()->true,()->true,huge.now,EPOCH+1000,1000).interval==null);
        FakeClock over=new FakeClock();AtomicInteger no=new AtomicInteger();
        require(ClockDiagnosticPolicy.collect(over,d->{no.incrementAndGet();return sample(over,0,8001);},()->true,()->true,over.now,EPOCH+1000,1000).interval==null&&no.get()==1);
        FakeClock longRtt=new FakeClock();
        require(ClockDiagnosticPolicy.collect(longRtt,d->sample(longRtt,0,700),()->true,()->true,longRtt.now,EPOCH+1000,1000).interval==null);
        require(ClockDiagnosticPolicy.continuous(EPOCH+1000,1000,EPOCH+4500,4500));
        require(!ClockDiagnosticPolicy.continuous(EPOCH+1000,1000,EPOCH+5209,4500));
        require(!ClockDiagnosticPolicy.continuous(EPOCH+1000,1000,EPOCH+4500,100));
        require(!ClockDiagnosticPolicy.continuous(EPOCH+1000,1000,EPOCH+47000,47000));
        FakeClock anchorJump=new FakeClock();AtomicInteger aj=new AtomicInteger();
        var moved=ClockDiagnosticPolicy.collect(anchorJump,d->{aj.incrementAndGet();var z=sample(anchorJump,0,100);return new ClockEvidence.Sample(z.send+709,z.receive+709,z.monoSend,z.monoReceive,z.server);},()->true,()->true,anchorJump.now,EPOCH+1000,1000);
        require(moved.interval==null&&aj.get()==1&&moved.state.contains("不连续"));
        FakeClock noAnchor=new FakeClock();AtomicInteger na=new AtomicInteger();
        require(ClockDiagnosticPolicy.collect(noAnchor,d->{na.incrementAndGet();return sample(noAnchor,0,100);},()->true,()->true,noAnchor.now,-1,-1).interval==null&&na.get()==0);
        System.out.println("Clock diagnostic policy: "+assertions+" assertions passed; bounded attempts, cancellation, quota, deadline and no publish.");
    }
}
