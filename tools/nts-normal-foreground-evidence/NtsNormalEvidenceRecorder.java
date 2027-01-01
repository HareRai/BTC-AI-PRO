package expo.modules.btclocalanalysis;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.json.*;

/** TEST-ONLY compile-time overlay. Not present in normal source or deliverable
 * APK. Exact temporary emulator certificate and exact synthetic profile only.
 * Passive recorder never injects a frame, response, clock, risk, or decision.
 * Candidate private pair is NEVER copied to this recorder, even for a fixture. */
final class NtsNormalEvidenceRecorder implements AutoCloseable {
    private static final String TEMP_CERT="@AUDIT_TEMP_CERT_SHA256@";
    private static final String USER_CERT="8c156aaa867ab014b2dd6f310109244bfd0fccf1d9e352dc5be0409b5bfc2311";
    private static final String LAB_PROFILE="{\"capital\":\"20000\",\"risk\":\"1\",\"cap\":\"150\",\"min_rr\":\"1\",\"notional\":\"30000\",\"leverage\":\"2\",\"fee\":\"0.05\",\"slip\":\"0.02\",\"funding\":\"0.01\",\"max_rank\":\"98\",\"max_active\":2,\"minutes\":15,\"shares\":[50,30,20],\"enabled\":[\"趋势跟随\",\"趋势回调\",\"结构突破\",\"震荡区间\",\"假突破反转\",\"多周期共振\"]}";
    private static final Set<String> CALLS=new HashSet<>(Arrays.asList("warm","configure_explicit","probe","calibrate","initial","step","prepare","finalize","callback","take_frozen"));
    private static final long MAX_BYTES=256L*1024L*1024L;
    private static final int MAX_RECORDS=100000;
    private final ClosedAnalysisPane.NtsForegroundLease owner;
    private final File dir;
    private final FileOutputStream out;
    private long bytes;private int records,callId;
    private boolean closed;
    private static String hash(byte[] raw)throws Exception {
        StringBuilder b=new StringBuilder();for(byte x:MessageDigest.getInstance("SHA-256").digest(raw))b.append(String.format(Locale.ROOT,"%02x",x&255));return b.toString();
    }
    private static void need(boolean b,String why)throws IOException {if(!b)throw new IOException(why);}
    private static String signer(Context context)throws Exception {
        PackageInfo info=context.getPackageManager().getPackageInfo(context.getPackageName(),PackageManager.GET_SIGNING_CERTIFICATES);
        Signature[] signatures=info.signingInfo==null?null:info.signingInfo.getApkContentsSigners();
        need(signatures!=null&&signatures.length==1,"isolated certificate unavailable");
        return hash(signatures[0].toByteArray());
    }
    NtsNormalEvidenceRecorder(Context context,ClosedAnalysisPane.NtsForegroundLease lease)throws Exception{
        need(context!=null&&lease!=null&&lease.active()&&lease.job>0&&lease.generation>0&&LAB_PROFILE.equals(lease.risk),"non-synthetic or inactive owner");
        need("com.btcaipro.app.previewhistory".equals(context.getPackageName())&&TEMP_CERT.matches("[0-9a-f]{64}")&&
            !USER_CERT.equals(TEMP_CERT)&&TEMP_CERT.equals(signer(context)),"isolated temporary package/certificate refused");
        owner=lease;
        dir=new File(context.getFilesDir(),"normal-proof/epoch-"+lease.job+"-"+lease.generation);
        need(dir.mkdirs()&&!new File(dir,"nts-rolling.jsonl").exists(),"duplicate native evidence epoch");
        out=new FileOutputStream(new File(dir,"nts-rolling.jsonl"),false);
    }
    synchronized void record(JSONObject value)throws Exception{
        need(!closed&&value!=null&&Boolean.FALSE.equals(value.opt("ready"))&&Boolean.FALSE.equals(value.opt("publish")),"no publication receipt");
        byte[] b=(value.toString()+"\n").getBytes(StandardCharsets.UTF_8);
        need(b.length>0&&b.length<=16*1024*1024&&bytes+b.length<=MAX_BYTES&&records<MAX_RECORDS,"exact raw evidence cap");
        out.write(b);bytes+=b.length;records++;
    }
    JSONObject call(NtsProductWorkerChannelResearch worker,String mode,String raw,long deadline)throws Exception{
        need(worker==owner.worker&&owner.active()&&CALLS.contains(mode)&&raw!=null&&raw.length()<=12*1024*1024,"exact owner dispatch");
        if("configure_explicit".equals(mode))need(LAB_PROFILE.equals(raw),"synthetic profile only");
        JSONObject receipt=worker.call(mode,raw,owner.job,owner.generation,deadline);
        JSONObject result=receipt.getJSONObject("result");
        need(!result.has("pair_raw")&&!result.has("private_only")&&Boolean.FALSE.equals(result.opt("ready"))&&Boolean.FALSE.equals(result.opt("publish")),"private data prohibited");
        JSONObject row=new JSONObject().put("id",++callId).put("mode",mode).put("raw",raw)
            .put("before_us",receipt.getLong("before_us")).put("after_us",receipt.getLong("after_us"))
            .put("wall_before",receipt.getLong("wall_before")).put("wall_after",receipt.getLong("wall_after"))
            .put("warm_poll_timeouts",0).put("result",result).put("ready",false).put("publish",false);
        if("configure_explicit".equals(mode))row.put("revision",owner.job).put("owner_generation",owner.generation);
        record(row);
        if("initial".equals(mode)){
            String phase=new JSONObject(raw).getString("phase");
            need("prefix".equals(phase)||"full".equals(phase),"initial evidence phase");
            save("nts-"+phase+".json",raw);
        }
        return receipt;
    }
    void source(NtsStreamingProvider provider)throws Exception{
        need(provider==owner.source&&provider.current()==null,"source must be revoked before archiving");
        save("nts-source.json",new JSONObject().put("rows",new JSONArray(provider.rawEvidence())).put("os",new JSONArray(provider.corroborationEvidence())).toString());
    }
    private void save(String name,String raw)throws Exception{
        byte[] b=raw.getBytes(StandardCharsets.UTF_8);
        need(b.length<=12*1024*1024,"exact initial/source evidence cap");
        File file=new File(dir,name),tmp=new File(dir,name+".tmp");
        need(!file.exists()&&!tmp.exists(),"duplicate exact evidence");
        try(FileOutputStream f=new FileOutputStream(tmp)){f.write(b);}
        need(tmp.renameTo(file),"evidence rename");
    }
    @Override public synchronized void close()throws IOException{
        if(!closed){closed=true;out.close();}
    }
}
