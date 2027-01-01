package expo.modules.btclocalanalysis;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.SystemClock;
import org.json.JSONObject;

/** Normal explicit dual foreground acquisition; no reflection, lab package,
 * synthetic profile, old interval reuse, extra market request, or publication. */
final class NtsForegroundSession {
    static final class Result {
        final NtsForegroundRolling.End end;
        final boolean cleaned;
        final String network;
        Result(NtsForegroundRolling.End e,boolean c,String n){end=e;cleaned=c;network=n;}
    }
    static String validatedNetwork(Context context){
        try{
            ConnectivityManager cm=(ConnectivityManager)context.getSystemService(Context.CONNECTIVITY_SERVICE);
            Network n=cm==null?null:cm.getActiveNetwork();
            NetworkCapabilities c=n==null?null:cm.getNetworkCapabilities(n);
            android.net.LinkProperties p=n==null?null:cm.getLinkProperties(n);
            return n!=null&&c!=null&&p!=null&&p.getInterfaceName()!=null&&
                c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)&&
                c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)?n.toString()+":"+p.getInterfaceName():"";
        }catch(RuntimeException unavailable){return "";}
    }
    private static boolean preflight(Context context,ClosedAnalysisPane.NtsForegroundLease lease)throws InterruptedException{
        if(Build.VERSION.SDK_INT<33)return false;
        long originWall=System.currentTimeMillis(),originElapsed=SystemClock.elapsedRealtime(),until=originElapsed+330000L;
        String prior="";long since=0L;
        while(lease.active()&&SystemClock.elapsedRealtime()<until){
            long w=System.currentTimeMillis(),m=SystemClock.elapsedRealtime();
            if(w<originWall||m<originElapsed||Math.abs((w-originWall)-(m-originElapsed))>10L)return false;
            String current=validatedNetwork(context);
            if(!current.equals(prior)){prior=current;since=m;}
            long phase=Math.floorMod(w,300000L);
            if(!current.isEmpty()&&m-since>=10000L&&((phase>=30000L&&phase<=36000L)||(phase>=90000L&&phase<=96000L))){
                try{long nt=SystemClock.currentNetworkTimeClock().millis();if(nt>=1500000000000L&&nt<=9999999999999L)return true;}
                catch(RuntimeException unavailable){/* existing local comparator only */}
            }
            Thread.sleep(100L);
        }
        return false;
    }
    private static boolean need(boolean b){if(!b)throw new IllegalStateException("foreground admission refused");return b;}
    static Result run(Context context,ClosedAnalysisPane.NtsForegroundLease lease){
        NtsForegroundRolling.End[] terminal={NtsForegroundRolling.End.TERMINAL};
        String network="";
        boolean clean=false;
        NtsNormalEvidenceRecorder recorder=null;
        try{
            need(lease.active()&&"com.btcaipro.app.previewhistory".equals(context.getPackageName()));
            final NtsNormalEvidenceRecorder proof=new NtsNormalEvidenceRecorder(context,lease);recorder=proof;
            NtsProductWorkerChannelResearch worker=NtsProductWorkerChannelResearch.open(context,lease::active,
                SystemClock.elapsedRealtime()+10000L,lease::rememberWorker);
            need(proof.call(worker,"warm","",SystemClock.elapsedRealtime()+90000L)
                .getJSONObject("result").optBoolean("warm"));
            need(proof.call(worker,"configure_explicit",lease.risk,SystemClock.elapsedRealtime()+10000L)
                .getJSONObject("result").optBoolean("profile_accepted"));
            lease.status("等待独立授时与安全行情窗口；未发布策略。");
            need(preflight(context,lease)&&lease.marketPermit());
            network=validatedNetwork(context);need(!network.isEmpty());
            NtsStreamingProvider provider=new NtsStreamingProvider(context);
            lease.rememberSource(provider);
            need(provider.startForeground(lease));
            long until=SystemClock.elapsedRealtime()+80000L;
            while(lease.active()&&!provider.finished()&&provider.current()==null&&SystemClock.elapsedRealtime()<until)Thread.sleep(100L);
            need(lease.active()&&provider.current()!=null);
            Thread.sleep(2L);
            need(NtsInitialEvidenceCapture.awaitOpening(provider,lease::active)&&lease.marketPermit()&&network.equals(validatedNetwork(context)));
            need(lease.markAcquisition());
            NtsInitialEvidenceCapture.RollingGate gate=new NtsInitialEvidenceCapture.RollingGate(){
                public String observe(String envelope,long deadline)throws Exception{
                    need(lease.active()&&SystemClock.elapsedRealtime()<deadline);
                    JSONObject response=proof.call(worker,"initial",envelope,deadline).getJSONObject("result");
                    need(lease.active()&&!response.optBoolean("refused")&&Boolean.FALSE.equals(response.opt("ready"))&&
                        Boolean.FALSE.equals(response.opt("publish"))&&SystemClock.elapsedRealtime()<=deadline);
                    return response.toString();
                }
                public void rateLimit(long now,long delay){lease.rateLimit(now,delay);}
                public boolean continueSameConnection(NtsInitialEvidenceCapture.Handoff h)throws Exception{
                    need(lease.active()&&lease.socket==h.transport&&lease.source==h.source&&lease.worker==worker);
                    terminal[0]=NtsForegroundRolling.run(h,lease,context,worker,lease,proof);
                    return true; // handoff ended; typed outcome above is NOT market readiness.
                }
            };
            NtsInitialEvidenceCapture capture=new NtsInitialEvidenceCapture(provider,gate,lease::active,lease::rememberSocket);
            NtsInitialEvidenceCapture.Result result=capture.run();
            if(!result.conditionalBothEndpoints||result.reads!=19)terminal[0]=NtsForegroundRolling.End.TERMINAL;
        }catch(InterruptedException interrupted){
            Thread.currentThread().interrupt();
        }catch(Exception refused){
            // No exception text, raw worker data, risk input or private ticket exposed.
        }finally{
            if(!lease.active())terminal[0]=NtsForegroundRolling.End.STOPPED;
            clean=lease.closeAndJoin();
            if(recorder!=null){
                try{
                    if(lease.source!=null)recorder.source(lease.source);
                    recorder.record(new JSONObject().put("event","cleanup").put("end",terminal[0].name())
                        .put("readerJoined",clean).put("workerOwnerRevoked",lease.workerJoined)
                        .put("sourceJoined",lease.sourceJoined).put("socketJoined",lease.socketJoined)
                        .put("displayCleared",lease.displayCleared).put("termination",lease.socket==null?"":lease.socket.terminationSummary())
                        .put("networkEnded",lease.socket!=null&&lease.socket.networkEnded())
                        .put("timingFault",lease.socket!=null&&lease.socket.timingFailure()!=null)
                        .put("volumeFault",lease.socket!=null&&lease.socket.volumeRegression()).put("ready",false).put("publish",false));
                }catch(Exception incomplete){/* replay refuses incomplete evidence, no new current grant */}
                finally{try{recorder.close();}catch(Exception ignored){}}
            }
        }
        return new Result(terminal[0],clean,network);
    }
}
