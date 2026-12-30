package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.HashSet;

/** Coordinate-only incident fence across all eight periods. No rejected OHLCV,
 * socket, strategy or other evidence survives. The original full quiet time
 * AND the affected candle close precede a fresh independently verified session.
 */
final class RollingVolumeFence {
    static final long QUIET_MS=300000L, STEP=60000L;
    static final int MAX=16;
    static final class Incident{
        final String period;
        final long open,received,deadline;
        Incident(String period,long open,long received){
            long step=FormingVolumeStop.step(period);
            long offset="1w".equals(period)?345600000L:0L;
            if(step==0L||open<1500000000000L||open>9999999999999L||
                Math.floorMod(open-offset,step)!=0L||received<open||received-open>=step)
                throw new IllegalArgumentException("volume incident coordinates");
            this.period=period;this.open=open;this.received=received;
            this.deadline=Math.max(open+step,received+QUIET_MS);
        }
        String coordinate(){return period+":"+open;}
    }
    private final List<Incident> incidents=new ArrayList<>();
    private boolean blocked;
    synchronized void block(){blocked=true;}
    synchronized boolean blocked(){return blocked;}
    synchronized List<Incident> snapshot(){return Collections.unmodifiableList(new ArrayList<>(incidents));}
    synchronized void add(String period,long open,long received){
        if(blocked)return;
        try{
            Incident incoming=new Incident(period,open,received);
            for(int i=0;i<incidents.size();i++){
                Incident old=incidents.get(i);
                if(old.period.equals(period)&&old.open==open){
                    if(received>old.received)incidents.set(i,incoming);
                    return;
                }
            }
            if(incidents.size()>=MAX){blocked=true;return;}
            incidents.add(incoming);
        }catch(IllegalArgumentException e){blocked=true;}
    }
    synchronized long remaining(long wall){
        if(blocked||wall<0L)return Long.MAX_VALUE;
        long wait=0L;
        for(Incident i:incidents)wait=Math.max(wait,Math.max(0L,i.deadline-wall));
        return wait;
    }
    synchronized boolean ready(long startWall){return remaining(startWall)==0L;}
    /** Exact identity prevents a late proof from clearing a newer incident.
     * The key includes period because different candles can share one open.
     * Outside-window exclusions remain distinct from repaired history. */
    synchronized boolean clear(List<Incident> supplied,List<String> confirmed,List<String> outside){
        if(blocked||supplied==null||supplied.size()!=incidents.size()||confirmed==null||outside==null)return false;
        Set<String> expected=new HashSet<>(),actual=new HashSet<>();
        for(int i=0;i<incidents.size();i++){
            if(incidents.get(i)!=supplied.get(i))return false;
            expected.add(incidents.get(i).coordinate());
        }
        for(String x:confirmed)if(x==null||!actual.add(x))return false;
        for(String x:outside)if(x==null||!actual.add(x))return false;
        if(!expected.equals(actual))return false;
        incidents.clear();return true;
    }
    synchronized String serialize(){
        if(blocked)return "blocked";
        StringBuilder b=new StringBuilder();
        for(Incident x:incidents){
            if(b.length()>0)b.append(',');
            b.append(x.coordinate()).append(':').append(x.received);
        }
        return b.toString();
    }
    static RollingVolumeFence restore(String text){
        RollingVolumeFence result=new RollingVolumeFence();
        if(text==null||text.length()>MAX*35){result.block();return result;}
        if(text.isEmpty())return result;
        if("blocked".equals(text)){result.block();return result;}
        try{
            for(String item:text.split(",",-1)){
                String[] parts=item.split(":",-1);
                // Version 1 persisted only observed 1m coordinates. Preserve
                // those incidents on upgrade; never interpret a new period as 1m.
                String period=parts.length==2?"1m":parts.length==3?parts[0]:"";
                int i=parts.length==2?0:1;
                if(FormingVolumeStop.step(period)==0L||!parts[i].matches("[0-9]{13}")||!parts[i+1].matches("[0-9]{13}"))
                    throw new IllegalArgumentException("invalid volume fence");
                int before=result.incidents.size();
                result.add(period,Long.parseLong(parts[i]),Long.parseLong(parts[i+1]));
                if(result.blocked||result.incidents.size()!=before+1)throw new IllegalArgumentException("duplicate volume fence");
            }
        }catch(RuntimeException e){result.block();}
        return result;
    }
}
