package expo.modules.btclocalanalysis;

import android.content.Context;
import android.net.Uri;
import android.os.*;
import android.webkit.*;
import java.io.ByteArrayInputStream;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Prospective private native channel. Dedicated, non-visible local-only
 * document; no JavascriptInterface, no evaluateJavascript, no DOM result
 * path, no public URL or account. The caller owns the original foreground
 * generation/profile/source/ACK and deadlines; this transport never grants
 * risk or market readiness. Prospective guarded native-only positive-pair operation; not packaged or wired. */
public final class NtsProductWorkerChannelResearch implements AutoCloseable {
    private static final String HOST="btc-private-worker.invalid",ORIGIN="https://"+HOST,ENTRY=ORIGIN+"/product-native-port.html";
    private static final Set<String> ASSETS=new HashSet<>(Arrays.asList(
        "product-native-port.html","product-native-port.js","risk-worker.js","risk-subset.json",
        "annotated_types-0.7.0-py3-none-any.whl","typing_extensions-4.15.0-py3-none-any.whl",
        "typing_inspection-0.4.2-py3-none-any.whl","pydantic_core-2.41.5-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
        "pydantic-2.12.5-py3-none-any.whl","pyodide.js","pyodide.mjs","pyodide.asm.mjs","pyodide.asm.wasm",
        "python_stdlib.zip","pyodide-lock.json"));
    private static final Set<String> PRIVATE_ASSETS=new HashSet<>(Arrays.asList("product-native-port.html","product-native-port.js","risk-worker.js","risk-subset.json"));
    private static final Set<String> MODES=new HashSet<>(Arrays.asList(
        "warm","configure_explicit","probe","calibrate","initial","step","prepare","finalize","callback","take_frozen","revoke"));
    private static final int REPLY_CAP=8192,PAIR_REPLY_CAP=512*1024,RAW_CAP=12*1024*1024;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final BooleanSupplier owner;
    private final AtomicBoolean closed=new AtomicBoolean(false),busy=new AtomicBoolean(false);
    private final CompletableFuture<Void> ready=new CompletableFuture<>(),stopped=new CompletableFuture<>();
    // UI-thread only. The port never appears in a JavaScript global.
    private WebView web;private WebMessagePort nativePort;private Pending pending;
    private int serial;private boolean transferred,bootstrapped;
    private volatile boolean observedPrivatePairRefusal;
    boolean observedPrivatePairRefusal(){return observedPrivatePairRefusal;}
    private static final class Pending {
        final int id;final String mode;final long deadline;final CompletableFuture<JSONObject> reply;
        long before,wall;
        Pending(int id,String mode,long deadline,CompletableFuture<JSONObject> r){this.id=id;this.mode=mode;this.deadline=deadline;reply=r;}
    }
    private NtsProductWorkerChannelResearch(BooleanSupplier owner){this.owner=owner;}
    private static void check(boolean ok){if(!ok)throw new IllegalStateException("native private worker channel refused");}
    private boolean active(){try{return !closed.get()&&owner!=null&&owner.getAsBoolean();}catch(RuntimeException e){return false;}}
    private static boolean main(){return Looper.myLooper()==Looper.getMainLooper();}
    private static long elapsed(){return SystemClock.elapsedRealtime();}
    public static NtsProductWorkerChannelResearch open(Context context,BooleanSupplier owner,long deadline)throws Exception{
        return open(context,owner,deadline,null);
    }
    public static NtsProductWorkerChannelResearch open(Context context,BooleanSupplier owner,long deadline,
            java.util.function.Consumer<NtsProductWorkerChannelResearch> remember)throws Exception{
        check(!main()&&context!=null&&owner!=null&&elapsed()<deadline);
        NtsProductWorkerChannelResearch c=new NtsProductWorkerChannelResearch(owner);
        try{
            if(remember!=null)remember.accept(c);
            c.ui.post(()->{try{if(!c.active()||elapsed()>=deadline)throw new IllegalStateException("owner revoked");c.create(context);}
                catch(Throwable e){c.failUI();}});
            c.ready.get(Math.max(1L,deadline-elapsed()),TimeUnit.MILLISECONDS);
            check(c.active()&&elapsed()<=deadline);return c;
        }catch(Exception e){c.close();throw new IllegalStateException("native private worker bootstrap refused");}
    }
    private static String mime(String n){
        if(n.endsWith(".html"))return "text/html";if(n.endsWith(".js")||n.endsWith(".mjs"))return "application/javascript";
        if(n.endsWith(".json"))return "application/json";if(n.endsWith(".wasm"))return "application/wasm";
        if(n.endsWith(".zip")||n.endsWith(".whl"))return "application/zip";return "application/octet-stream";
    }
    private static WebResourceResponse denied(){return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));}
    private void create(Context context){
        check(main()&&active()&&web==null);web=new WebView(context);
        WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setSupportMultipleWindows(false);
        s.setDomStorageEnabled(false);s.setJavaScriptCanOpenWindowsAutomatically(false);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean onRenderProcessGone(WebView v,RenderProcessGoneDetail detail){failUI();return true;}
            @Override public void onPageStarted(WebView v,String url,android.graphics.Bitmap icon){
                if(v!=web||!ENTRY.equals(url)||transferred)failUI();
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                Uri u=r.getUrl();String path=u.getPath();
                if(!"GET".equals(r.getMethod())||!"https".equals(u.getScheme())||!HOST.equals(u.getEncodedAuthority())||
                    u.getEncodedQuery()!=null||path==null||path.length()<2||!ASSETS.contains(path.substring(1)))return denied();
                String n=path.substring(1);
                try{
                    Map<String,String> h=new HashMap<>();
                    h.put("Content-Security-Policy","default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; frame-src 'none'; form-action 'none'");
                    h.put("X-Content-Type-Options","nosniff");h.put("Cache-Control","no-store");
                    return new WebResourceResponse(mime(n),n.endsWith(".wasm")||n.endsWith(".zip")||n.endsWith(".whl")?null:"UTF-8",200,"OK",h,context.getAssets().open("btc-local/"+(PRIVATE_ASSETS.contains(n)?"product-private/":"")+n));
                }catch(Exception e){return denied();}
            }
            @Override public void onPageFinished(WebView v,String url){
                if(v!=web||!active()||!ENTRY.equals(url)||transferred){failUI();return;}
                try{
                    WebMessagePort[] ports=v.createWebMessageChannel();check(ports!=null&&ports.length==2);
                    nativePort=ports[0];
                    nativePort.setWebMessageCallback(new WebMessagePort.WebMessageCallback(){
                        @Override public void onMessage(WebMessagePort which,WebMessage message){receive(which,message);}
                    });
                    transferred=true;
                    v.postWebMessage(new WebMessage("BTC_NATIVE_ONLY_V1",new WebMessagePort[]{ports[1]}),Uri.parse(ORIGIN));
                }catch(Throwable e){failUI();}
            }
        });
        web.loadUrl(ENTRY);
    }
    private void receive(WebMessagePort which,WebMessage message){
        final long after=SystemClock.elapsedRealtimeNanos()/1000L,wallAfter=System.currentTimeMillis();
        try{
            check(main()&&active()&&which==nativePort&&message!=null&&(message.getPorts()==null||message.getPorts().length==0));
            String raw=message.getData();
            boolean privatePair=bootstrapped&&pending!=null&&"take_native_pair".equals(pending.mode);
            check(raw!=null&&raw.length()<=(privatePair?PAIR_REPLY_CAP:REPLY_CAP));JSONObject r=new JSONObject(raw);
            if(!bootstrapped){
                check(r.length()==1&&"ready".equals(r.getString("channel"))&&pending==null);
                bootstrapped=true;ready.complete(null);return;
            }
            Pending p=pending;check(p!=null&&elapsed()<=p.deadline&&r.length()==2&&r.opt("id") instanceof Integer&&r.getInt("id")==p.id);
            JSONObject result=r.getJSONObject("result");
            check(Boolean.FALSE.equals(result.opt("ready"))&&Boolean.FALSE.equals(result.opt("publish"))&&after>=p.before&&wallAfter>=p.wall);
            if(privatePair&&!Boolean.TRUE.equals(result.opt("refused"))){
                check(result.length()==4&&Boolean.TRUE.equals(result.opt("private_only"))&&result.opt("pair_raw") instanceof String&&
                    result.getString("pair_raw").length()>0&&result.getString("pair_raw").length()<=240000);
            }else check(!result.has("pair_raw")&&!result.has("private_only"));
            JSONObject receipt=new JSONObject().put("before_us",p.before).put("wall_before",p.wall)
                .put("after_us",after).put("wall_after",wallAfter).put("result",result);
            check(active()&&elapsed()<=p.deadline);
            if(privatePair&&Boolean.TRUE.equals(result.opt("refused")))observedPrivatePairRefusal=true;
            pending=null;p.reply.complete(receipt);
            if(Boolean.TRUE.equals(result.opt("refused")))failUI();
        }catch(Throwable e){failUI();}
    }
    public JSONObject call(String mode,String raw,int revision,int ownerGeneration,long deadline)throws Exception{
        check(MODES.contains(mode)); // general caller can NEVER obtain raw pair
        return callInternal(mode,raw,revision,ownerGeneration,deadline);
    }
    private JSONObject callInternal(String mode,String raw,int revision,int ownerGeneration,long deadline)throws Exception{
        check(!main()&&active()&&elapsed()<deadline&&(MODES.contains(mode)||"take_native_pair".equals(mode))&&raw!=null&&raw.length()<=RAW_CAP&&busy.compareAndSet(false,true));
        CompletableFuture<JSONObject> answer=new CompletableFuture<>();
        try{
            ui.post(()->{
                try{
                    check(active()&&bootstrapped&&nativePort!=null&&pending==null&&elapsed()<deadline&&serial<Integer.MAX_VALUE);
                    Pending p=new Pending(++serial,mode,deadline,answer);pending=p;
                    p.before=SystemClock.elapsedRealtimeNanos()/1000L;p.wall=System.currentTimeMillis();
                    // Encode outer dispatch only. Exact raw proof JSON remains a string.
                    String command=new JSONObject().put("id",p.id).put("mode",mode).put("raw",raw)
                        .put("before",p.before).put("wall_before",p.wall).put("revision",revision).put("owner_generation",ownerGeneration).toString();
                    check(active()&&elapsed()<=deadline);nativePort.postMessage(new WebMessage(command));
                }catch(Throwable e){answer.completeExceptionally(new IllegalStateException("private worker dispatch refused"));failUI();}
            });
            JSONObject r=answer.get(Math.max(1L,deadline-elapsed()),TimeUnit.MILLISECONDS);
            // A terminal validated refusal is returned only as a refusal.
            if(!Boolean.TRUE.equals(r.getJSONObject("result").opt("refused")))check(active()&&elapsed()<=deadline);
            return r;
        }catch(Exception e){close();throw new IllegalStateException("private worker response refused");}
        finally{busy.set(false);}
    }
    /** Exact native-only take, then the two original rollback transactions.
     * Only a bounded verdict leaves this method, never either private ticket.
     * The caller must use ACTUAL original fresh current ACK/source/worker
     * proof and original deadline, not a fixture or a cached boolean.
     * No product path invokes this prospective operation yet. */
    NtsDualRollbackCoordinatorResearch.Verdict takeAndRehearse(
        long finalSerial,long session,int revision,int ownerGeneration,long deadline,
        String explicitRisk,NtsProductEpochFenceResearch fence,NtsProductEpochFenceResearch.Current current,
        Set<NtsPrivatePairAdapterResearch.Stamp> provenNativeStamps,NtsPrivatePairAdapterResearch.Stamp observed,
        BooleanSupplier actualNativeFresh,LocalStrategyJournal journal){
        NtsPrivatePairAdapterResearch.Receipt privateReceipt=null;
        try{
            BooleanSupplier guard=()->active()&&elapsed()<=deadline&&fence!=null&&fence.guard(current,actualNativeFresh);
            check(!main()&&finalSerial>0&&finalSerial<=9007199254740991L&&session>0&&session<=9007199254740991L&&
                revision>=0&&ownerGeneration>0&&journal!=null&&guard.getAsBoolean());
            String raw=new JSONObject().put("serial",finalSerial).put("session",session).put("revision",revision)
                .put("owner_generation",ownerGeneration).toString();
            JSONObject response=callInternal("take_native_pair",raw,revision,ownerGeneration,deadline).getJSONObject("result");
            check(!response.optBoolean("refused")&&response.length()==4&&guard.getAsBoolean());
            privateReceipt=NtsPrivatePairAdapterResearch.accept(response.getString("pair_raw"),explicitRisk,
                fence,current,provenNativeStamps,observed,guard);
            check(guard.getAsBoolean());
            NtsDualRollbackCoordinatorResearch.Verdict verdict=NtsPrivatePairAdapterResearch.rehearse(privateReceipt,fence,current,guard,journal);
            if(!guard.getAsBoolean()||verdict==NtsDualRollbackCoordinatorResearch.Verdict.STALE){close();return NtsDualRollbackCoordinatorResearch.Verdict.STALE;}
            return verdict;
        }catch(Exception e){close();return NtsDualRollbackCoordinatorResearch.Verdict.STALE;}
        finally{if(privateReceipt!=null)privateReceipt.revoke();}
    }
    NtsDualRollbackCoordinatorResearch.Verdict takeAndRehearseBound(
        long finalSerial,long session,int revision,int ownerGeneration,long deadline,
        String explicitRisk,NtsProductEpochFenceResearch fence,NtsProductEpochFenceResearch.Current current,
        Set<NtsPrivatePairAdapterResearch.Stamp> provenNativeStamps,NtsPrivatePairAdapterResearch.Stamp observed,
        BooleanSupplier actualNativeFresh,LocalStrategyJournal journal,java.util.function.BiPredicate<Long,Long> originalDecisionGuard){
        NtsPrivatePairAdapterResearch.Receipt privateReceipt=null;
        try{
            BooleanSupplier guard=()->active()&&elapsed()<=deadline&&fence!=null&&fence.guard(current,actualNativeFresh);
            check(!main()&&finalSerial>0&&finalSerial<=9007199254740991L&&session>0&&session<=9007199254740991L&&
                revision>=0&&ownerGeneration>0&&journal!=null&&originalDecisionGuard!=null&&guard.getAsBoolean());
            String raw=new JSONObject().put("serial",finalSerial).put("session",session).put("revision",revision)
                .put("owner_generation",ownerGeneration).toString();
            JSONObject response=callInternal("take_native_pair",raw,revision,ownerGeneration,deadline).getJSONObject("result");
            check(!response.optBoolean("refused")&&response.length()==4&&guard.getAsBoolean());
            privateReceipt=NtsPrivatePairAdapterResearch.accept(response.getString("pair_raw"),explicitRisk,
                fence,current,provenNativeStamps,observed,guard);
            check(guard.getAsBoolean());
            NtsDualRollbackCoordinatorResearch.Verdict verdict=NtsPrivatePairAdapterResearch.rehearseBound(privateReceipt,fence,current,guard,journal,originalDecisionGuard);
            if(!guard.getAsBoolean()||verdict==NtsDualRollbackCoordinatorResearch.Verdict.STALE){close();return NtsDualRollbackCoordinatorResearch.Verdict.STALE;}
            return verdict;
        }catch(Exception e){close();return NtsDualRollbackCoordinatorResearch.Verdict.STALE;}
        finally{if(privateReceipt!=null)privateReceipt.revoke();}
    }
    private void failUI(){
        closed.set(true);ready.completeExceptionally(new IllegalStateException("private channel revoked"));
        if(pending!=null){pending.reply.completeExceptionally(new IllegalStateException("private channel revoked"));pending=null;}
        if(nativePort!=null){try{nativePort.close();}catch(RuntimeException ignored){}nativePort=null;}
        try{
            if(web!=null){WebView w=web;web=null;w.stopLoading();w.destroy();}
            stopped.complete(null);
        }catch(Throwable e){stopped.completeExceptionally(new IllegalStateException("private channel teardown refused"));}
    }
    /** Owner release requires this exact teardown receipt, not mere close(). */
    public boolean closeAndAwait(long deadline){
        close();if(main())return stopped.isDone()&&!stopped.isCompletedExceptionally();
        try{stopped.get(Math.max(1,deadline-elapsed()),TimeUnit.MILLISECONDS);return elapsed()<=deadline;}
        catch(Exception e){return false;}
    }
    @Override public void close(){closed.set(true);if(main())failUI();else ui.post(this::failUI);}
}
