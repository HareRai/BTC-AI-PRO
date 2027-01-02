package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.function.BooleanSupplier;
import java.text.ParsePosition;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Bounded, serial sampling of two independent pages. Pure policy for deterministic tests. */
public final class ClosedPairPolicy {
    public enum Reason {
        NETWORK("网络异常或超时"), RATE_LIMIT("行情接口限流，已暂停读取"),
        QUOTA_WAIT("行情额度已用尽，主动停止读取"),
        HTTP("行情HTTP响应异常"), RESPONSE("行情响应异常"),
        BOUNDARY("收盘边界已变化"), DEADLINE("读取时间上限"),
        CANCELLED("读取已取消");
        public final String label;
        Reason(String label) { this.label=label; }
    }
    public static final class Failure extends Exception {
        public final Reason reason;
        public final long cooldownMs;
        public final String limitCode;
        public final String quotaHint;
        public Failure(Reason reason) { this(reason, reason==Reason.RATE_LIMIT?MIN_RATE_COOLDOWN_MS:0L, ""); }
        private Failure(Reason reason,long cooldownMs,String limitCode) {
            this(reason,cooldownMs,limitCode,"");
        }
        private Failure(Reason reason,long cooldownMs,String limitCode,String quotaHint) {
            super(reason.label);this.reason=reason;this.cooldownMs=cooldownMs;this.limitCode=limitCode;this.quotaHint=quotaHint;
        }
    }
    // BingX 100410 specifies a 300s endpoint block. For ambiguous HTTP limits
    // use the same conservative minimum and honor a longer explicit wait.
    public static final long MIN_RATE_COOLDOWN_MS=300000L;
    private static final Pattern DELTA=Pattern.compile("[0-9]{1,30}");
    private static final Pattern MESSAGE=Pattern.compile("(?i)retry after ([0-9]{13}) *\\(in ([0-9]{1,30})s\\)");
    private static long seconds(String text) {
        if(text==null||!DELTA.matcher(text).matches())return 0L;
        try {
            long n=Long.parseLong(text);
            return n>Long.MAX_VALUE/1000L?Long.MAX_VALUE:n*1000L;
        }catch(NumberFormatException e){return Long.MAX_VALUE;}
    }
    public static long rateDelay(String retryAfter,String message,long wall) {
        long delay=MIN_RATE_COOLDOWN_MS;
        if(retryAfter!=null&&retryAfter.length()<=128){
            String value=retryAfter.trim();
            delay=Math.max(delay,seconds(value));
            SimpleDateFormat df=new SimpleDateFormat("EEE, dd MMM yyyy HH:mm:ss zzz",Locale.US);
            df.setLenient(false);df.setTimeZone(TimeZone.getTimeZone("GMT"));
            ParsePosition pos=new ParsePosition(0);Date date=df.parse(value,pos);
            if(date!=null&&pos.getIndex()==value.length()&&wall>=0&&date.getTime()>wall)
                delay=Math.max(delay,date.getTime()-wall);
        }
        if(message!=null&&message.length()<=512){
            Matcher m=MESSAGE.matcher(message);
            if(m.find()){
                long until=Long.parseLong(m.group(1));
                if(wall>=0&&until>wall)delay=Math.max(delay,until-wall);
                delay=Math.max(delay,seconds(m.group(2)));
            }
        }
        return delay;
    }
    public static Failure rateLimit(String code,String retryAfter,String message,long wall) {
        return rateLimit(code,retryAfter,message,wall,null,null);
    }
    private static String quotaNumber(String value){
        if(value==null||!value.trim().matches("[0-9]{1,9}"))return "未知";
        return Long.toString(Long.parseLong(value.trim()));
    }
    public static Failure rateLimit(String code,String retryAfter,String message,long wall,String remain,String expire) {
        String bounded=("HTTP 418".equals(code)||"HTTP 429".equals(code)||"100410".equals(code))?code:"";
        return new Failure(Reason.RATE_LIMIT,rateDelay(retryAfter,message,wall),bounded,
            "额度余量 "+quotaNumber(remain)+" · 窗口毫秒 "+quotaNumber(expire));
    }
    public static long cooldownUntil(long now,long prior,long duration) {
        long wait=Math.max(MIN_RATE_COOLDOWN_MS,duration);
        return Math.max(prior,now>Long.MAX_VALUE-wait?Long.MAX_VALUE:now+wait);
    }
    /** Restore only same-boot monotonic deadlines; never believe a changed wall clock. */
    public static long restoreCooldown(long now,int boot,int savedBoot,long deadline,long duration) {
        if(deadline==0L&&duration==0L)return 0L;
        if(deadline<=0L||duration<=0L)return cooldownUntil(now,0L,MIN_RATE_COOLDOWN_MS);
        if(boot>=0&&savedBoot==boot)return deadline;
        // A reboot or unavailable boot identity may have reset the monotonic
        // clock. Conservatively start the last confirmed wait again.
        return cooldownUntil(now,0L,duration);
    }
    // Rate-limit headers are advisory observations, never authorize a faster
    // request or a bypass. A known depleted window pauses all local analysis
    // routes conservatively (IP group visibility may be shared). No polling
    // to check whether the quota returned; keep the conservative bounded pacing.
    public static final class QuotaGuard {
        private long until;
        public synchronized long remaining(long now) { return Math.max(0L,until-now); }
        public synchronized void observeSuccess(String remain,String expire,long now) {
            if(remain==null||!remain.trim().matches("0{1,12}"))return;
            long wait=10000L; // documented IP window when reset hint is unavailable
            if(expire!=null&&expire.trim().matches("[0-9]{1,30}")){
                try{wait=Long.parseLong(expire.trim());}
                catch(NumberFormatException e){wait=Long.MAX_VALUE;}
            }
            // Allow for response and window-clock granularity. Saturate rather
            // than overflow into permitting a request too early.
            wait=wait>Long.MAX_VALUE-1000L?Long.MAX_VALUE:wait+1000L;
            long target=now>Long.MAX_VALUE-wait?Long.MAX_VALUE:now+wait;
            until=Math.max(until,target);
        }
        public synchronized void requireReady(long now)throws Failure {
            long left=remaining(now);
            if(left>0)throw new Failure(Reason.QUOTA_WAIT,left,"Remain=0");
        }
    }
    // Same Android process only; not a claim about the exchange's current IP
    // quota, other app installs, or background activity outside this app.
    static final QuotaGuard PUBLIC_QUOTA=new QuotaGuard();
    public interface Clock {
        long wall();
        long elapsed();
        void sleep(long duration) throws InterruptedException;
    }
    public interface Reader<T> {
        T read(String period,long end) throws Failure;
    }
    public static final class Result<T> {
        public final List<T> pages;
        public final Reason reason;
        public final int requests;
        public final long cooldownMs;
        public final String limitCode;
        public final String quotaHint;
        Result(List<T> pages,Reason reason,int requests) {this(pages,reason,requests,null);}
        Result(List<T> pages,Reason reason,int requests,Failure failure) {
            this.pages=Collections.unmodifiableList(new ArrayList<>(pages));
            this.reason=reason;this.requests=requests;
            this.cooldownMs=reason==Reason.RATE_LIMIT?(failure==null?MIN_RATE_COOLDOWN_MS:failure.cooldownMs):
                reason==Reason.QUOTA_WAIT&&failure!=null?failure.cooldownMs:0L;
            this.limitCode=failure==null?"":failure.limitCode;
            this.quotaHint=failure==null?"":failure.quotaHint;
        }
        public String rateLabel(String input) {
            if(reason==Reason.QUOTA_WAIT){
                long secs=cooldownMs/1000L+(cooldownMs%1000L==0?0:1);
                return input+" · "+reason.label+"（"+limitCode+"），至少等待"+secs+"秒";
            }
            if(reason!=Reason.RATE_LIMIT)return reason==null?"":reason.label;
            long mins=cooldownMs/60000L+(cooldownMs%60000L==0?0L:1L);
            return input+" · "+reason.label+(limitCode.isEmpty()?"":"（"+limitCode+"）")+"，至少等待"+mins+"分钟"+(quotaHint.isEmpty()?"":" · "+quotaHint);
        }
    }

    private final Clock clock;
    private final long deadline;
    private long lastStarted;
    private boolean started;
    private int attempts;
    // Reduce bursts without lengthening the original 95-second admission window.
    public static final long REQUEST_GAP_MS=3500L;
    public int attempts(){return attempts;}
    public ClosedPairPolicy(Clock clock,long deadline){this.clock=clock;this.deadline=deadline;}
    private static long boundary(long wall,long step,long offset){return Math.floorDiv(wall-offset,step)*step+offset;}
    private Reason availability(BooleanSupplier active) {
        if(!active.getAsBoolean())return Reason.CANCELLED;
        return clock.elapsed()>=deadline?Reason.DEADLINE:null;
    }

    // Every higher timeframe boundary is also a UTC five-minute boundary.
    // Wait before opening a socket, rather than using now-obsolete pages or
    // raising request frequency. The minute itself is still checked at capture.
    public static final long LIVE_BUDGET_MS=95000L;
    private static final long WINDOW_MS=300000L, SETTLE_MS=2000L;
    public static long liveWindowDelay(long wall) {
        long phase=Math.floorMod(wall,WINDOW_MS);
        if(phase<SETTLE_MS)return SETTLE_MS-phase;
        long remaining=WINDOW_MS-phase;
        return remaining<=LIVE_BUDGET_MS?remaining+SETTLE_MS:0L;
    }
    public static boolean awaitLiveWindow(Clock clock,BooleanSupplier active)throws InterruptedException {
        long wall=clock.wall(),elapsed=clock.elapsed();
        long delay=liveWindowDelay(wall);
        while(active.getAsBoolean()){
            long spent=clock.elapsed()-elapsed;
            if(spent<0||Math.abs(clock.wall()-wall-spent)>500L||spent>delay+500L)return false;
            long remaining=liveWindowDelay(clock.wall());
            if(remaining==0)return true;
            clock.sleep(Math.min(remaining,250L));
        }
        return false;
    }

    /** For same-session public metadata; same global pacing/deadline, never retries. */
    public <T> Result<T> readOne(String name,Reader<T> reader,BooleanSupplier active)throws InterruptedException {
        Reason reason=availability(active);
        if(reason==null&&started)clock.sleep(Math.max(0,REQUEST_GAP_MS-(clock.elapsed()-lastStarted)));
        if(reason==null)reason=availability(active);
        if(reason!=null)return new Result<>(Collections.emptyList(),reason,0);
        lastStarted=clock.elapsed();started=true;attempts++;
        try {
            T row=reader.read(name,0);
            reason=availability(active);
            if(reason==null&&row==null)reason=Reason.RESPONSE;
            return reason==null?new Result<>(Collections.singletonList(row),null,1):
                new Result<>(Collections.emptyList(),reason,1);
        } catch(Failure e){return new Result<>(Collections.emptyList(),e.reason,1,e);}
    }

    public <T> Result<T> read(String period,long step,long offset,Reader<T> reader,BooleanSupplier active) throws InterruptedException {
        return readPair(period,step,offset,reader,active,null);
    }
    /** Independent public history fallback only; no replacement pair or live signal. */
    public <T> Result<T> readHistoricalMinute(Reader<T> reader,BooleanSupplier active,HistoricalReadPacer pacer)throws InterruptedException {
        if(pacer==null)throw new IllegalArgumentException("history pacer required");
        return readPair("1m",60000L,0L,reader,active,pacer);
    }
    private <T> Result<T> readPair(String period,long step,long offset,Reader<T> reader,BooleanSupplier active,HistoricalReadPacer historyMinute) throws InterruptedException {
        int requests=0;
        // Only the minute interval gets one replacement pair. Other intervals
        // retain the existing two-read behavior; no retry on 429 or invalid data.
        final int maxPairs=historyMinute==null&&"1m".equals(period)?2:1;
        for(int attempt=0;attempt<maxPairs;attempt++){
            Reason reason=availability(active);
            if(reason!=null)return new Result<>(Collections.emptyList(),reason,requests);
            long end=boundary(clock.wall(),step,offset);
            List<T> pair=new ArrayList<>(2);
            Failure lastFailure=null;
            for(int page=0;page<2;page++){
                reason=availability(active);
                if(reason!=null)break;
                if(started)clock.sleep(Math.max(0,REQUEST_GAP_MS-(clock.elapsed()-lastStarted)));
                reason=availability(active);
                if(reason!=null)break;
                if(page==0&&historyMinute!=null){
                    // Anchor only after monotonic pacing, actual wall pacing,
                    // and a safe minute window. No cross-boundary reuse.
                    try{historyMinute.beforeMinutePair(active);}
                    catch(Failure failure){reason=failure.reason;lastFailure=failure;break;}
                    reason=availability(active);
                    if(reason!=null)break;
                    end=boundary(clock.wall(),step,offset);
                }
                if(boundary(clock.wall(),step,offset)!=end){reason=Reason.BOUNDARY;break;}
                lastStarted=clock.elapsed();started=true;requests++;attempts++;
                try {
                    T response=reader.read(period,end);
                    reason=availability(active);
                    if(reason!=null)break;
                    if(boundary(clock.wall(),step,offset)!=end){reason=Reason.BOUNDARY;break;}
                    if(response==null){reason=Reason.RESPONSE;break;}
                    pair.add(response);
                }catch(Failure failure){reason=failure.reason;lastFailure=failure;break;}
            }
            if(reason==null&&pair.size()==2)return new Result<>(pair,null,requests);
            if(reason==null)reason=Reason.RESPONSE;
            // Throw away *both* old pages rather than mix timestamps or reuse
            // a first page from the failed pair.
            if(attempt+1>=maxPairs||(reason!=Reason.NETWORK&&reason!=Reason.BOUNDARY))
                return new Result<>(Collections.emptyList(),reason,requests,lastFailure);
        }
        throw new AssertionError("unreachable");
    }
}
