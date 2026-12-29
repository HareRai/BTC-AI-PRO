package expo.modules.btclocalanalysis;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.HashSet;

/** Coordinate-only incident fence. No rejected OHLCV, socket, strategy or
 * other market evidence survives. It is cleared only by an exact new-session
 * proof after independent, original eight-period admission. */
final class RollingVolumeFence {
    static final long QUIET_MS=300000L, STEP=60000L;
    static final int MAX=16;
    static final class Incident{
        final long open,received;
        Incident(long open,long received){
            if(open<1500000000000L||open>9999999999999L||open%STEP!=0L||
                received<open||received-open>=STEP)throw new IllegalArgumentException("volume incident coordinates");
            this.open=open;this.received=received;
        }
    }
    private final List<Incident> incidents=new ArrayList<>();
    private boolean blocked;
    synchronized void block(){blocked=true;}
    synchronized boolean blocked(){return blocked;}
    synchronized List<Incident> snapshot(){return Collections.unmodifiableList(new ArrayList<>(incidents));}
    synchronized void add(long open,long received){
        if(blocked)return;
        try{
            Incident incoming=new Incident(open,received);
            for(int i=0;i<incidents.size();i++){
                Incident old=incidents.get(i);
                if(old.open==open){
                    if(received>old.received)incidents.set(i,incoming);
                    return;
                }
            }
            if(incidents.size()>=MAX){blocked=true;return;}
            incidents.add(incoming);
        }catch(IllegalArgumentException e){blocked=true;}
    }
    synchronized boolean ready(long startWall){
        if(blocked)return false;
        for(Incident i:incidents)if(startWall<i.received||startWall-i.received<QUIET_MS)return false;
        return true;
    }
    /** Exact reference identity prevents a late proof from clearing a new or
     * updated incident. The worker must account for each affected coordinate;
     * outside-window exclusions are not claims of repaired historical data. */
    synchronized boolean clear(List<Incident> supplied,List<Long> confirmed,List<Long> outside){
        if(blocked||supplied==null||supplied.size()!=incidents.size()||confirmed==null||outside==null)return false;
        Set<Long> expected=new HashSet<>(),actual=new HashSet<>();
        for(int i=0;i<incidents.size();i++){
            if(incidents.get(i)!=supplied.get(i))return false;
            expected.add(incidents.get(i).open);
        }
        for(Long x:confirmed)if(x==null||!actual.add(x))return false;
        for(Long x:outside)if(x==null||!actual.add(x))return false;
        if(!expected.equals(actual))return false;
        incidents.clear();return true;
    }
    synchronized String serialize(){
        if(blocked)return "blocked";
        StringBuilder b=new StringBuilder();
        for(Incident x:incidents){
            if(b.length()>0)b.append(',');
            b.append(x.open).append(':').append(x.received);
        }
        return b.toString();
    }
    static RollingVolumeFence restore(String text){
        RollingVolumeFence result=new RollingVolumeFence();
        if(text==null||text.length()>MAX*30){result.block();return result;}
        if(text.isEmpty())return result;
        if("blocked".equals(text)){result.block();return result;}
        try{
            for(String item:text.split(",",-1)){
                String[] parts=item.split(":",-1);
                if(parts.length!=2||!parts[0].matches("[0-9]{13}")||!parts[1].matches("[0-9]{13}"))
                    throw new IllegalArgumentException("invalid volume fence");
                int before=result.incidents.size();
                result.add(Long.parseLong(parts[0]),Long.parseLong(parts[1]));
                if(result.blocked||result.incidents.size()!=before+1)throw new IllegalArgumentException("duplicate volume fence");
            }
        }catch(RuntimeException e){result.block();}
        return result;
    }
}
