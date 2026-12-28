package expo.modules.btclocalanalysis;

import java.util.List;

/** Read-only receipt for the 19 successful public REST observations of one
 * captured session. No price, strategy, or market-readiness input is returned. */
final class RestClockLedger {
    static final int COUNT=19;
    private static final String[] ORDER={
        "1w","1w","1d","1d","4h","4h","1h","1h","30m","30m","15m","15m","5m","5m",
        "contracts","premiumIndex","fundingRate","1m","1m"
    };
    static final class Entry {
        final String label;
        final Object requested,received,requestedElapsed,receivedElapsed,closedEnd;
        Entry(String label,Object requested,Object received,Object requestedElapsed,Object receivedElapsed){
            this(label,requested,received,requestedElapsed,receivedElapsed,null);
        }
        Entry(String label,Object requested,Object received,Object requestedElapsed,Object receivedElapsed,Object closedEnd){
            this.label=label;this.requested=requested;this.received=received;
            this.requestedElapsed=requestedElapsed;this.receivedElapsed=receivedElapsed;this.closedEnd=closedEnd;
        }
    }
    static final class Result {
        final int verified;
        final String reason;
        Result(int verified,String reason){this.verified=verified;this.reason=reason;}
        String receipt(){return "REST收发时钟证据 · "+verified+"/"+COUNT+" 条 · "+reason+"。仅时间诊断，不改变实时准入。";}
    }
    private static boolean integer(Object v){return v instanceof Long||v instanceof Integer;}
    private static boolean epoch(long t){return t>=1500000000000L&&t<=9999999999999L;}
    private static Result fail(int n,String reason){return new Result(n,reason);}
    static Result audit(long startWall,long startMono,long endWall,long endMono,int attempts,List<Entry> entries){
        if(entries==null||entries.size()!=COUNT||attempts!=COUNT)return fail(0,"完整19次成功读取证据不足或有额外尝试");
        if(!epoch(startWall)||!epoch(endWall)||endWall<startWall||startMono<0||endMono<startMono||
            endMono-startMono>=95000L||endWall-startWall>=95000L||
            Math.abs((endWall-startWall)-(endMono-startMono))>10L)return fail(0,"采集终点与起点时钟不连续");
        long prevStart=-1,prevEnd=-1,prevEndWall=-1;
        for(int i=0;i<COUNT;i++){
            Entry e=entries.get(i);
            if(e==null||!ORDER[i].equals(e.label))return fail(i,"读取顺序或类型不符");
            if(!integer(e.requested)||!integer(e.received)||!integer(e.requestedElapsed)||!integer(e.receivedElapsed))
                return fail(i,"缺少实际收发双时钟");
            long w0=((Number)e.requested).longValue(),w1=((Number)e.received).longValue(),
                m0=((Number)e.requestedElapsed).longValue(),m1=((Number)e.receivedElapsed).longValue();
            if(w0<startWall||w1<w0||w1>endWall||m0<startMono||m1<m0||m1>endMono||
                m1-m0>12000L||w1-w0>12000L)return fail(i,"收发超出本次采集或时间上限");
            if(Math.abs((w0-startWall)-(m0-startMono))>10L||
                Math.abs((w1-startWall)-(m1-startMono))>10L||
                Math.abs((w1-w0)-(m1-m0))>5L)return fail(i,"读取期间手机时钟不连续");
            if(i>0&&(m0<=prevEnd||w0<=prevEndWall||m0-prevStart<3500L))
                return fail(i,"读取重叠、重复或间隔不足");
            prevStart=m0;prevEnd=m1;prevEndWall=w1;
        }
        return new Result(COUNT,"本轮19条原始双时钟连续，未校准交易所时间");
    }
}
