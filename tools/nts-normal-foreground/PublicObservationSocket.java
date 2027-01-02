package expo.modules.btclocalanalysis;

import android.os.SystemClock;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.charset.CodingErrorAction;
import java.nio.ByteBuffer;
import java.util.HashSet;
import java.util.Arrays;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.zip.GZIPInputStream;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;
import okio.ByteString;
import org.json.JSONObject;

/**
 * Foreground-only bounded public strategy evidence transport. This is separate
 * from the existing React Native quote feed and never paints a ticker, polls
 * in the background, creates notifications or sends trades. Currently not
 * instantiated by any shipped screen. Raw events still require original Python
 * collector/REST validation and complete risk/journal integration.
 */
final class PublicObservationSocket implements AutoCloseable {
    static final String URL="wss://open-api-swap.bingx.com/swap-market";
    static final String[] TOPICS={"BTC-USDT@trade","BTC-USDT@kline_1m","BTC-USDT@kline_5m",
        "BTC-USDT@kline_15m","BTC-USDT@kline_30m","BTC-USDT@kline_1h","BTC-USDT@kline_4h",
        "BTC-USDT@kline_1d","BTC-USDT@kline_1w"};
    static final String DUAL_MODE="closed-dual-v1";
    private final boolean dual;
    private final String[] topics;
    private String dualFault;
    PublicObservationSocket(){this(false);}
    PublicObservationSocket(boolean dual){
        this.dual=dual;
        this.topics=dual?new String[]{TOPICS[0]}:TOPICS.clone();
    }
    boolean isDual(){return dual;}
    private void rejectDual(){dualFault="双通道收到不允许的实时消息；会话已阻断";stop("DUAL_SCHEMA");}
    private final OkHttpClient client=new OkHttpClient.Builder()
        .connectTimeout(10,TimeUnit.SECONDS).followRedirects(false).followSslRedirects(false)
        .retryOnConnectionFailure(false).build();
    private final ScheduledExecutorService timer=Executors.newSingleThreadScheduledExecutor();
    private final LiveFrameBuffer buffer=new LiveFrameBuffer();
    private RollingFrameBuffer rolling;
    private ScheduledFuture<?> initialTimeout;
    private long initialDeadline;
    private volatile long session;
    private long clockStartWall,clockStartElapsed;
    private volatile boolean opened,closed;
    private boolean wireEnded; // only explicit remote transport failure after exact rolling activation
    // Immutable first-close receipt. All values are fixed categories or numeric
    // counters; no exception messages, payloads, reference profiles or tickets.
    private String termination;
    synchronized String terminationSummary(){return termination;}
    private synchronized void markStop(String code){
        if(termination!=null)return;
        long elapsed=SystemClock.elapsedRealtime();
        termination="cause="+code+" mode="+(dual?"dual":"nine")+" phase="+(rolling==null?"initial":"rolling")+
            " session="+session+" age_ms="+(session==0?0L:elapsed-clockStartElapsed)+
            " elapsed="+elapsed+" wall="+System.currentTimeMillis()+" frames="+frameNumber+
            " ack="+acknowledgements.size()+"/"+topics.length+
            " buffer="+buffer.rejectionReceipt()+" wire_eligible="+wireEnded+
            " gate="+(preReadGate==null?"none":preReadGate.failure()==null?"none":preReadGate.failure());
        try{android.util.Log.i("BTCObservation",termination);}catch(RuntimeException ignored){}
    }
    private synchronized void stop(String code){
        if(closed)return;
        markStop(code);close();
    }
    private java.util.function.Consumer<FormingVolumeStop.Regression> volumeStopListener;
    private Runnable rollingInvalidated;
    synchronized boolean onRollingInvalidated(Runnable listener){
        if(rolling==null||!rolling.active()||closed)return false;
        if(rollingInvalidated!=null)throw new IllegalStateException("duplicate rolling listener");
        rollingInvalidated=listener;return true;
    }
    synchronized void setVolumeStopListener(java.util.function.Consumer<FormingVolumeStop.Regression> listener){
        if(socket!=null||session!=0||closed)throw new IllegalStateException("volume listener must precede start");
        volumeStopListener=listener;
    }
    private LiveReadGate preReadGate;
    private final FormingVolumeStop formingVolumeStop=new FormingVolumeStop();
    private int frameNumber;
    // A scheduling hint only (never passed as authoritative quote evidence).
    private volatile long latestTradeHint;
    private final Set<String> acknowledgements=new HashSet<>();
    private WebSocket socket;
    synchronized void start() {
        if(socket!=null || session!=0 || closed)throw new IllegalStateException("same-session only");
        initialDeadline=SystemClock.elapsedRealtime()+LiveFrameBuffer.DURATION_MS;
        socket=client.newWebSocket(new Request.Builder().url(URL).build(),new WebSocketListener(){
            @Override public void onOpen(WebSocket ws,Response response) {
                synchronized(PublicObservationSocket.this){
                    if(closed){ws.cancel();return;}
                    long wall=System.currentTimeMillis(),elapsed=SystemClock.elapsedRealtime();
                    session=buffer.begin(wall,elapsed);
                    clockStartWall=wall;clockStartElapsed=elapsed;
                    preReadGate=new LiveReadGate(wall,elapsed);
                    for(String topic:topics){
                        try {
                            String msg=new JSONObject().put("id",topic).put("dataType",topic).put("reqType","sub").toString();
                            if(!ws.send(msg)){stop("SUBSCRIBE_SEND");return;}
                        }catch(Exception e){stop("SUBSCRIBE_ENCODE");return;}
                    }
                    opened=true;
                }
            }
            @Override public void onMessage(WebSocket ws,String text){record(ws,text);}
            @Override public void onMessage(WebSocket ws,ByteString bytes){
                try{record(ws,decode(bytes));}catch(IOException | RuntimeException e){stop("DECODE_REJECT");}
            }
            @Override public void onFailure(WebSocket ws,Throwable t,Response r){
                boolean retryable=r==null&&t instanceof IOException&&
                    !(t instanceof javax.net.ssl.SSLException)&&!(t instanceof java.net.ProtocolException);
                // Classify without message contents. Same retry predicate as before.
                String kind=r!=null?"WIRE_HTTP_"+r.code():t instanceof javax.net.ssl.SSLException?"WIRE_TLS":
                    t instanceof java.net.ProtocolException?"WIRE_PROTOCOL":
                    t instanceof java.net.SocketTimeoutException?"WIRE_TIMEOUT":
                    t instanceof java.io.EOFException?"WIRE_EOF":
                    t instanceof java.net.SocketException?"WIRE_SOCKET":
                    t instanceof IOException?"WIRE_IO":"WIRE_OTHER";
                transportEnded(retryable,kind);
            }
            @Override public void onClosing(WebSocket ws,int code,String reason){transportEnded(retryableClose(code),"WIRE_CLOSE_"+code);}
            @Override public void onClosed(WebSocket ws,int code,String reason){transportEnded(retryableClose(code),"WIRE_CLOSE_"+code);}
        });
        // Bound the entire attempt including connection setup, not just WS time.
        initialTimeout=timer.schedule(()->stop("INITIAL_DEADLINE"),
            Math.max(0L,initialDeadline-SystemClock.elapsedRealtime()),TimeUnit.MILLISECONDS);
        // Callers wait for currentSession() rather than inventing an opened session.
    }
    private static boolean retryableClose(int code){return code==1000||code==1001||code==1012||code==1013;}
    private synchronized void transportEnded(boolean retryable,String kind){
        // Cancellation, watchdog, malformed data, clock/volume faults and
        // TLS/protocol/HTTP rejection never turn into an automatic retry.
        if(!closed&&rolling!=null&&rolling.active()&&retryable&&timingFailure()==null)wireEnded=true;
        stop(kind);
    }
    synchronized boolean networkEnded(){return wireEnded;}
    long currentSession(){return opened&&!closed?session:0;}
    boolean isClosed(){return closed;}
    // The actual onOpen coordinates for this still-active session, never a
    // caller's guessed socket start or an earlier disconnected session.
    synchronized CaptureClockBracket.Point captureClockStart(long expected){
        return expected!=0L&&expected==currentSession()
            ?new CaptureClockBracket.Point(clockStartWall,clockStartElapsed):null;
    }
    synchronized boolean readyForReads(){
        if(currentSession()==0||preReadGate==null)return false;
        boolean ready=preReadGate.ready(System.currentTimeMillis(),SystemClock.elapsedRealtime());
        if(preReadGate.failure()!=null)stop("READ_CLOCK_GATE");
        return ready;
    }
    synchronized boolean volumeRegression(){return formingVolumeStop.failure()!=null;}
    synchronized FormingVolumeStop.Regression volumeRegressionReceipt(){return formingVolumeStop.regression();}
    synchronized String timingFailure(){
        String early=formingVolumeStop.failure();
        return dualFault!=null?dualFault:early!=null?early:preReadGate==null?null:preReadGate.failure();
    }
    private synchronized void record(WebSocket ws,String raw) {
        long id=currentSession();
        long wall=System.currentTimeMillis(),elapsed=SystemClock.elapsedRealtime();
        if(id==0 || preReadGate==null){stop("INACTIVE_FRAME");return;}
        if(!preReadGate.check(wall,elapsed)){stop("FRAME_CLOCK_GATE");return;}
        if(!(rolling==null?buffer.append(id,wall,elapsed,raw):rolling.append(id,wall,elapsed,raw))){
            stop(rolling==null?"INITIAL_BUFFER_REJECT":"ROLLING_BUFFER_REJECT");return;
        }
        frameNumber++;
        // Native reply is recorded in the raw trace for later Python replay;
        // no incoming market field is trusted here.
        if("Ping".equals(raw)){
            if(!ws.send("Pong")){stop("PONG_SEND");return;}
            preReadGate.heartbeat();
        } else {
            try {
                JSONObject obj=new JSONObject(raw);
                Object code=obj.opt("code"),value=obj.opt("id"),data=obj.opt("data");
                if(Integer.valueOf(0).equals(code)&&value instanceof String&&
                    Arrays.asList(topics).contains(value)&&(data==null||data==JSONObject.NULL||
                    (data instanceof org.json.JSONArray&&((org.json.JSONArray)data).length()==0))){
                    if(dual&&obj.opt("dataType")!=null&&obj.opt("dataType")!=JSONObject.NULL&&!"".equals(obj.opt("dataType"))&&!TOPICS[0].equals(obj.opt("dataType"))){rejectDual();return;}
                    if(!acknowledgements.add((String)value)){stop("DUPLICATE_ACK");return;}
                    if(acknowledgements.size()==topics.length)preReadGate.acknowledge();
                } else if(Integer.valueOf(0).equals(code)&&acknowledgements.contains(TOPICS[0])
                    &&TOPICS[0].equals(obj.opt("dataType"))&&data instanceof org.json.JSONArray){
                    if(dual&&(value!=null&&value!=JSONObject.NULL||((org.json.JSONArray)data).length()==0)){rejectDual();return;}
                    org.json.JSONArray rows=(org.json.JSONArray)data;
                    for(int i=0;i<rows.length();i++){
                        JSONObject trade=rows.optJSONObject(i);
                        if(trade==null||!"BTC-USDT".equals(trade.opt("s")))continue;
                        Object t=trade.opt("T");
                        if(t instanceof Long||t instanceof Integer){
                            long timestamp=((Number)t).longValue();
                            if(timestamp>0)latestTradeHint=Math.max(latestTradeHint,timestamp);
                        }
                    }
                } else if(!dual&&Integer.valueOf(0).equals(code)&&obj.opt("dataType") instanceof String
                    &&acknowledgements.contains((String)obj.opt("dataType"))
                    &&((String)obj.opt("dataType")).startsWith("BTC-USDT@kline_")
                    &&"BTC-USDT".equals(obj.opt("s"))&&data instanceof org.json.JSONArray){
                    String period=((String)obj.opt("dataType")).substring("BTC-USDT@kline_".length());
                    org.json.JSONArray rows=(org.json.JSONArray)data;
                    for(int i=0;i<rows.length();i++){
                        JSONObject row=rows.optJSONObject(i);
                        if(row==null)continue;
                        Object t=row.opt("T"),v=row.opt("v");
                        if((t instanceof Long||t instanceof Integer)&&v instanceof String){
                            formingVolumeStop.observe(period,((Number)t).longValue(),(String)v,wall,frameNumber);
                            // Fail-only early stop. Subsequent REST reads are
                            // cancelled; nothing from this session is reused.
                            if(formingVolumeStop.failure()!=null){
                                // Revoke native current evidence before notifying the
                                // coordinate-only persistent incident fence.
                                markStop("VOLUME_REGRESSION");close();
                                if(volumeStopListener!=null)volumeStopListener.accept(formingVolumeStop.regression());
                                return;
                            }
                        }
                    }
                } else if(dual){rejectDual();return;}
            } catch(Exception ignored){ if(dual)rejectDual(); /* original parser will reject invalid evidence */ }
        }
    }
    synchronized LiveFrameBuffer.Snapshot snapshot(long expected) {
        if(rolling!=null||expected==0 || expected!=currentSession() || !readyForReads())return null;
        LiveFrameBuffer.Snapshot value=buffer.snapshot(expected,System.currentTimeMillis(),SystemClock.elapsedRealtime());
        if(value==null)stop("INITIAL_SNAPSHOT_REJECT");
        return value;
    }
    /** Foreground rolling-controller handoff.
     * Caller must have independently completed the strict initial worker replay.
     * All subsequent frames are retained from the exact original prefix.
     */
    synchronized boolean continueAfterVerifiedInitial(LiveFrameBuffer.Snapshot initial,long originalDeadline){
        if(rolling!=null||initial==null||initial.session!=currentSession()||!readyForReads()){
            stop("HANDOFF_INVALID");return false;
        }
        long wall=System.currentTimeMillis(),elapsed=SystemClock.elapsedRealtime();
        long deadline=Math.min(initialDeadline,originalDeadline);
        LiveFrameBuffer.Snapshot current=buffer.snapshot(initial.session,wall,elapsed);
        RollingFrameBuffer candidate=new RollingFrameBuffer();
        if(!candidate.activate(initial,current,deadline)){
            stop("HANDOFF_REJECT");return false;
        }
        // Not an extension of acquisition: the initial replay and its exact
        // prefix were accepted before the existing hard deadline.
        rolling=candidate;
        buffer.invalidate(session);
        if(initialTimeout==null||!initialTimeout.cancel(false)){
            stop("HANDOFF_DEADLINE");return false;
        }
        timer.scheduleAtFixedRate(this::rollingWatchdog,250L,250L,TimeUnit.MILLISECONDS);
        return true;
    }
    private synchronized void rollingWatchdog(){
        if(rolling==null||currentSession()==0)return;
        if(!readyForReads()||!rolling.checkAlive(session,System.currentTimeMillis(),SystemClock.elapsedRealtime()))
            stop("ROLLING_WATCHDOG");
    }
    synchronized RollingFrameBuffer.Batch rollingCheckpoint(long expected){
        if(rolling==null||expected!=currentSession()||!readyForReads()){
            stop("ROLLING_CHECKPOINT_INVALID");return null;
        }
        RollingFrameBuffer.Batch value=rolling.checkpoint(expected,System.currentTimeMillis(),SystemClock.elapsedRealtime());
        if(!rolling.active())stop("ROLLING_INACTIVE");
        return value;
    }
    synchronized RollingFrameBuffer.Receipt acknowledgeRolling(RollingFrameBuffer.Batch issued,long next){
        if(rolling==null||!readyForReads()){stop("ROLLING_ACK_INVALID");return null;}
        RollingFrameBuffer.Receipt value=rolling.acknowledge(issued,next,System.currentTimeMillis(),SystemClock.elapsedRealtime());
        if(!value.accepted)stop("ROLLING_ACK_REJECT");
        return value;
    }
    /** Transport freshness only. Call again immediately before any future
     * transaction or display, under the trusted native session controller. */
    synchronized boolean currentRollingAcknowledgement(RollingFrameBuffer.Receipt receipt,long expected){
        if(rolling==null||expected!=currentSession()||!readyForReads())return false;
        boolean value=rolling.currentAcknowledgement(receipt,expected,System.currentTimeMillis(),SystemClock.elapsedRealtime());
        if(!rolling.active())stop("ROLLING_INACTIVE");
        return value;
    }
    // Diagnostic-only terminal freeze of an already denied exact prefix.
    // No later market frames are added to the original immutable prefix and
    // no fresh-trade fallback is used. This cannot return a market snapshot.
    synchronized CaptureClockBracket.Point freezeDeniedPrefix(long expected,LiveFrameBuffer.Snapshot prefix){
        if(expected==0L||expected!=currentSession()||prefix==null||prefix.session!=expected||
            prefix.startWall!=clockStartWall||prefix.startElapsed!=clockStartElapsed)return null;
        long wall=System.currentTimeMillis(),elapsed=SystemClock.elapsedRealtime();
        markStop("DENIED_PREFIX_FROZEN");close();
        if(wall<prefix.wall||elapsed<prefix.elapsed)return null;
        return new CaptureClockBracket.Point(wall,elapsed);
    }
    // record() uses the same lock. Previously a new trade could arrive after
    // freshTradeHint() succeeded but before snapshot(), changing the evidence
    // to a future quote. Check the exact snapshot time and hint atomically.
    private synchronized LiveFrameBuffer.Snapshot freshSnapshot(long expected,long minuteEnd,long deadline) {
        if(rolling!=null||expected==0||expected!=currentSession()||!readyForReads())return null;
        long wall=System.currentTimeMillis(),elapsed=SystemClock.elapsedRealtime();
        if(LiveFrameBuffer.freshWaitSlice(wall,elapsed,deadline,minuteEnd)<=0)return null;
        return buffer.snapshotIfFresh(expected,wall,elapsed,latestTradeHint);
    }
    LiveFrameBuffer.Snapshot awaitFreshCapture(long expected,long minuteEnd,long deadline,
            BooleanSupplier active)throws InterruptedException{
        return awaitFreshCapture(expected,minuteEnd,deadline,active,false);
    }
    LiveFrameBuffer.Snapshot awaitFreshCapture(long expected,long minuteEnd,long deadline,
            BooleanSupplier active,boolean dualRolling)throws InterruptedException{
        long until=Math.min(deadline,SystemClock.elapsedRealtime()+3000L);
        // Stay on the same existing WS; no reconnect, additional REST read,
        // retiming or new price source. Preserve the original first 3s wait.
        boolean extra=false;
        while(active.getAsBoolean()&&expected!=0&&expected==currentSession()){
            LiveFrameBuffer.Snapshot fresh=freshSnapshot(expected,minuteEnd,until);
            if(fresh!=null)return active.getAsBoolean()&&fresh.elapsed<deadline?fresh:null;
            long wall=System.currentTimeMillis(),elapsed=SystemClock.elapsedRealtime();
            long hint=latestTradeHint;
            long wait=LiveFrameBuffer.quoteWaitSlice(wall,elapsed,until,minuteEnd,hint);
            if(wait<=0){
                // Only a known future trade on this same dual rolling
                // session can justify one additional bounded opportunity.
                // It is inside the original acquisition budget; if no
                // independently fresh packet exists, keep the strict denial.
                long next=dualRolling&&dual&&!extra&&elapsed>=until?
                    LiveFrameBuffer.dualFutureWaitUntil(wall,elapsed,deadline,minuteEnd,hint):elapsed;
                if(next<=elapsed)break;
                extra=true;until=next;
                android.util.Log.i("BTCObservation","initial_dual_wait_future lead_ms="+
                    (hint-wall)+" remaining_ms="+(until-elapsed));
                continue;
            }
            Thread.sleep(wait);
        }
        if(!active.getAsBoolean()||SystemClock.elapsedRealtime()>=deadline)return null;
        LiveFrameBuffer.Snapshot result=snapshot(expected);
        return result!=null&&result.elapsed<deadline?result:null;
    }
    @Override public synchronized void close(){
        if(closed)return;
        markStop("OWNER_CLOSE");
        closed=true;opened=false;buffer.invalidate(session);
        if(rolling!=null)rolling.invalidate();
        Runnable invalidated=rollingInvalidated;rollingInvalidated=null;
        try{if(invalidated!=null)invalidated.run();}catch(RuntimeException ignored){} // UI callback must not prevent socket cleanup
        if(socket!=null)socket.cancel();
        timer.shutdownNow();
        client.dispatcher().cancelAll();
        client.connectionPool().evictAll();
        client.dispatcher().executorService().shutdown();
    }
    boolean closeAndAwait(long deadline){
        close();
        java.util.concurrent.ExecutorService dispatch=client.dispatcher().executorService();
        boolean interrupted=false;
        try{
            while(!timer.isTerminated()||!dispatch.isTerminated()){
                long left=deadline-SystemClock.elapsedRealtime();if(left<=0L)return false;
                try{timer.awaitTermination(Math.min(100L,left),java.util.concurrent.TimeUnit.MILLISECONDS);
                    left=deadline-SystemClock.elapsedRealtime();if(left>0L)dispatch.awaitTermination(Math.min(100L,left),java.util.concurrent.TimeUnit.MILLISECONDS);}
                catch(InterruptedException e){interrupted=true;}
            }
            return isClosed()&&SystemClock.elapsedRealtime()<=deadline;
        }finally{if(interrupted)Thread.currentThread().interrupt();}
    }
    private static String utf8(byte[] bytes)throws IOException{
        return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
    }
    static String decode(ByteString message)throws IOException{
        if(message.size()>LiveFrameBuffer.MAX_FRAME_BYTES)throw new IOException("oversize");
        byte[] bytes=message.toByteArray();
        if(bytes.length<2 || (bytes[0]&255)!=31 || (bytes[1]&255)!=139)
            return utf8(bytes);
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        try(GZIPInputStream in=new GZIPInputStream(new ByteArrayInputStream(bytes))){
            byte[] chunk=new byte[4096];int n;
            while((n=in.read(chunk))!=-1){
                if(out.size()+n>LiveFrameBuffer.MAX_FRAME_BYTES)throw new IOException("oversize");
                out.write(chunk,0,n);
            }
        }
        return utf8(out.toByteArray());
    }
}
