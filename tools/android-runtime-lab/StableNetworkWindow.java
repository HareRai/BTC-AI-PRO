package org.btcaipro.rollinglab;

/** Test-only, actual app-UID default-network preflight. Never touches market
 * state or changes an admission timeout. All observations are supplied by
 * Android ConnectivityManager, no synthetic online status in production. */
final class StableNetworkWindow {
    static final long REQUIRED_MS=10000L, MAX_SAMPLE_GAP_MS=1000L;
    private long since=-1L,previous=-1L;
    private String state;
    boolean observe(long now,String current){
        if(now<0||now<previous){
            since=-1L;state=null;previous=now;return false;
        }
        if(previous>=0L&&now-previous>MAX_SAMPLE_GAP_MS){since=-1L;state=null;}
        previous=now;
        // Only the bounded exact form produced by networkState() is admitted.
        // The first component identifies the default Network, not a radio.
        if(current==null||!current.matches("[0-9]+ validated=true wifi=(true|false) cell=(true|false)")){
            since=-1L;state=null;return false;
        }
        if(!current.equals(state)){state=current;since=now;}
        return now-since>=REQUIRED_MS;
    }
}
