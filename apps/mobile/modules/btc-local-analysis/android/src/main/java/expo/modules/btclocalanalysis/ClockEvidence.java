package expo.modules.btclocalanalysis;

import java.util.List;

/** Conditional endpoint/local clock evidence only; never used to shift market data or allow a strategy. */
final class ClockEvidence {
    static final class Sample {
        final long send, receive, monoSend, monoReceive, server;
        Sample(long send,long receive,long monoSend,long monoReceive,long server){
            this.send=send;this.receive=receive;this.monoSend=monoSend;this.monoReceive=monoReceive;this.server=server;
        }
    }
    static final class Interval {
        final long lower,upper;
        Interval(long lower,long upper){this.lower=lower;this.upper=upper;}
        String receipt(){
            return "交易所时间相对手机墙钟的条件区间 ["+lower+", "+upper+"]ms"+
                (lower>0?"（提示手机相对该接口可能偏慢）":upper<0?"（提示手机相对该接口可能偏快）":"（不能排除无偏差）");
        }
    }
    static Interval assess(List<Sample> samples){
        if(samples==null||samples.size()<3||samples.size()>5)return null;
        long lo=Long.MIN_VALUE,hi=Long.MAX_VALUE;
        int valid=0;Sample previous=null;
        for(Sample s:samples){
            if(s==null||s.send<1500000000000L||s.receive<s.send||s.receive>9999999999999L
                ||s.server<1500000000000L||s.server>9999999999999L||s.monoSend<0||s.monoReceive<s.monoSend)return null;
            long wall=s.receive-s.send,mono=s.monoReceive-s.monoSend;
            if(wall>8000||mono>8000||Math.abs(wall-mono)>5)return null;
            if(previous!=null){
                long gapWall=s.send-previous.receive,gapMono=s.monoSend-previous.monoReceive;
                if(gapWall<0||gapMono<0||gapWall>10000||gapMono>10000||Math.abs(gapWall-gapMono)>5)return null;
            }
            previous=s;
            if(mono<=300){
                valid++;lo=Math.max(lo,s.server-s.receive-2);hi=Math.min(hi,s.server-s.send+2);
            }
        }
        return valid>=3&&lo<=hi&&hi-lo<=300&&lo>=-5000&&hi<=5000?new Interval(lo,hi):null;
    }
}
