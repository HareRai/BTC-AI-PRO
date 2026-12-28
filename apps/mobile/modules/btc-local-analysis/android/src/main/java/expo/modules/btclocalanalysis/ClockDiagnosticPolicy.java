package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.function.BooleanSupplier;
import java.util.regex.Pattern;

/** Separate bounded read-only diagnosis. No market receipt, quote, or readiness is returned. */
final class ClockDiagnosticPolicy {
    private static final Pattern FUTURE=Pattern.compile("实时准入未通过：实时行情未就绪 · 逐笔成交时间比采集时间晚 ([1-9][0-9]{0,3}) 毫秒，禁止使用未来报价\n仅为本次采集证据；真实策略发布未开放。");
    static boolean eligible(String terminal,boolean publicOnly,boolean recoveryPending){
        if(!publicOnly||recoveryPending||terminal==null||terminal.length()>600)return false;
        java.util.regex.Matcher match=FUTURE.matcher(terminal);
        return match.matches()&&Integer.parseInt(match.group(1))<=5000;
    }
    static boolean freshResponse(int status,boolean fromCache,java.util.List<String> ages){
        if(status!=200||fromCache||ages==null)return false;
        for(String age:ages)if(age==null||!"0".equals(age.trim()))return false;
        return true;
    }
    static boolean validTime(Object code,Object stamp){
        return Integer.valueOf(0).equals(code)&&stamp instanceof Long&&(Long)stamp>=1500000000000L&&(Long)stamp<=9999999999999L;
    }
    static final long GAP=3500L, BUDGET=30000L, PER_CALL=8000L;
    static final int MAX_READS=5;
    interface Clock {long elapsed(); void sleep(long ms)throws InterruptedException;}
    interface Reader {ClockEvidence.Sample read(long deadline)throws Exception;}
    static final class Result {
        final int completed;
        final ClockEvidence.Interval interval;
        final String state;
        Result(int completed,ClockEvidence.Interval interval,String state){this.completed=completed;this.interval=interval;this.state=state;}
        String receipt(){
            return "独立时钟核验 · "+completed+" 次响应 · "+state+
                (interval==null?"":"\n"+interval.receipt())+
                "\n仅供时差诊断；不调整手机时间、不放行行情或发布策略。";
        }
    }
    static Result collect(Clock clock,Reader reader,BooleanSupplier active,BooleanSupplier quota,long notBefore)throws Exception{
        if(clock==null||reader==null||active==null||quota==null)return new Result(0,null,"诊断不可用");
        long begin=clock.elapsed();
        if(begin<0||begin>Long.MAX_VALUE-BUDGET||notBefore<0||notBefore>begin+GAP)return new Result(0,null,"时间异常");
        long until=begin+BUDGET, next=Math.max(begin,notBefore);
        ArrayList<ClockEvidence.Sample> samples=new ArrayList<>();
        for(int i=0;i<MAX_READS;i++){
            while(active.getAsBoolean()&&quota.getAsBoolean()){
                long now=clock.elapsed();
                if(now<begin||now>=next||now>=until)break;
                clock.sleep(Math.min(100L,Math.min(next,until)-now));
            }
            if(!active.getAsBoolean())return new Result(samples.size(),null,"已取消");
            if(!quota.getAsBoolean())return new Result(samples.size(),null,"冷却或限额，停止");
            long before=clock.elapsed();
            if(before<begin||before>=until||until-before<100L)return new Result(samples.size(),null,"超时，停止");
            long callEnd=before+Math.min(until-before,PER_CALL);
            ClockEvidence.Sample sample=reader.read(callEnd);
            long after=clock.elapsed();
            if(!active.getAsBoolean())return new Result(samples.size(),null,"已取消");
            if(sample==null||after<before||after>=until||after>callEnd||sample.monoSend<before||sample.monoReceive>after||
                sample.monoReceive-sample.monoSend>PER_CALL)return new Result(samples.size(),null,"数据或时序异常，停止");
            samples.add(sample);
            if(!quota.getAsBoolean())return new Result(samples.size(),null,"冷却或限额，停止");
            next=after+Math.min(until-after,GAP);
        }
        ClockEvidence.Interval interval=ClockEvidence.assess(samples);
        return new Result(samples.size(),interval,interval==null?"有效证据不足或互相冲突":"条件区间已计算");
    }
}
