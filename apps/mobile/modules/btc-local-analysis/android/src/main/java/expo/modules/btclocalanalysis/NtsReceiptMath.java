package expo.modules.btclocalanalysis;

/** Native-receipt arithmetic for the approved independent reference. Only
 * the private JNI adapter may create a wire receipt after real NTS library
 * authentication and conditional native checks. This code independently
 * checks the sanitized packet header and timestamps, never a market quote.
 * 27ms guard / 100ppm are bounded reference-model assumptions, not a change to
 * any original market freshness, causality or risk threshold. */
final class NtsReceiptMath {
    private static final long NS=1000000000L, MILLION=1000000L, NTP_UNIX=2208988800L;
    static final class WireReceipt {
        final String gen,uid,network,source,destination,header;
        final boolean authenticated,conditional,ready,publish;
        final int version,stratum,leap;
        final long m0,m1,b0,b1,w0,w1,t1,t2,t3,t4,reference,rootDelay,dispersion,precision,rtt;
        WireReceipt(String gen,String uid,String network,String source,String destination,String header,
                    boolean authenticated,boolean conditional,boolean ready,boolean publish,int version,int stratum,int leap,
                    long m0,long m1,long b0,long b1,long w0,long w1,long t1,long t2,long t3,long t4,long reference,
                    long rootDelay,long dispersion,long precision,long rtt){
            this.gen=gen;this.uid=uid;this.network=network;this.source=source;this.destination=destination;this.header=header;
            this.authenticated=authenticated;this.conditional=conditional;this.ready=ready;this.publish=publish;this.version=version;this.stratum=stratum;this.leap=leap;
            this.m0=m0;this.m1=m1;this.b0=b0;this.b1=b1;this.w0=w0;this.w1=w1;this.t1=t1;this.t2=t2;this.t3=t3;this.t4=t4;this.reference=reference;
            this.rootDelay=rootDelay;this.dispersion=dispersion;this.precision=precision;this.rtt=rtt;
        }
    }
    private static boolean epochNs(long n){return n>=1500000000000000000L&&n<=2085978495999999999L;}
    private static boolean coordinate(long n){return n>=0L&&n<Long.MAX_VALUE-1000000000L;}
    private static boolean destination(String s){return "time.cloudflare.com:123".equals(s)||"162.159.200.1:123".equals(s)||"162.159.200.123:123".equals(s)||"[2606:4700:f1::1]:123".equals(s)||"[2606:4700:f1::123]:123".equals(s);}
    private static byte[] header(String h){
        if(h==null||h.length()!=96)return null;
        byte[] b=new byte[48];for(int i=0;i<b.length;i++){int a=Character.digit(h.charAt(2*i),16),c=Character.digit(h.charAt(2*i+1),16);if(a<0||c<0)return null;b[i]=(byte)(a*16+c);}return b;
    }
    private static long u32(byte[] b,int i){return ((long)(b[i]&255)<<24)|((long)(b[i+1]&255)<<16)|((long)(b[i+2]&255)<<8)|(b[i+3]&255L);}
    private static long stamp(byte[] b,int i){long s=u32(b,i)-NTP_UNIX;if(s<0)return -1;return s*NS+(u32(b,i+4)*NS>>32);}
    private static boolean within(long x,long y,long n){return Math.abs(x-y)<=n;}
    /** osTime/osElapsed/osWall were obtained from Android stock network clock
     * immediately after receiving the native callback. They are reject-only
     * corroboration by NtsTimeLedger, not used to choose interval endpoints. */
    static NtsTimeLedger.Sample derive(WireReceipt r,long osTime,long osElapsed,long osWall){
        return derive(r,osTime,osElapsed,osWall,osElapsed,osWall);
    }
    static NtsTimeLedger.Sample derive(WireReceipt r,long osTime,long osElapsed,long osWall,long osEndElapsed,long osEndWall){
        if(r==null||!r.authenticated||!r.conditional||r.ready||r.publish||!"time.cloudflare.com".equals(r.source)||!destination(r.destination)||r.version!=4||r.leap!=0||r.stratum<1||r.stratum>15)return null;
        if(!epochNs(r.w0)||!epochNs(r.w1)||!epochNs(r.t1)||!epochNs(r.t2)||!epochNs(r.t3)||!epochNs(r.t4)||!epochNs(r.reference)||
           !coordinate(r.m0)||!coordinate(r.m1)||!coordinate(r.b0)||!coordinate(r.b1)||r.m1<=r.m0||r.b1<r.b0||r.w1<r.w0)return null;
        long d=r.m1-r.m0;if(d>300000000L||!within(r.b1-r.b0,d,5000000L)||!within(r.w1-r.w0,d,5000000L)||
           !(r.w0<=r.t1&&r.t1<=r.t4&&r.t4<=r.w1&&r.reference<=r.t2&&r.t2<=r.t3)||r.t3-r.t2>d+1000L||
           r.rootDelay<0||r.rootDelay>300000000L||r.dispersion<0||r.dispersion>300000000L||r.precision<0||r.precision>300000000L||r.rtt<0)return null;
        byte[] b=header(r.header);if(b==null)return null;
        int flags=b[0]&255;if((flags>>6)!=0||((flags>>3)&7)!=4||(flags&7)!=4||(b[1]&255)!=r.stratum)return null;
        long delay=Math.floorDiv(((long)(int)u32(b,4))*NS,65536L),disp=u32(b,8)*NS/65536L;
        int exponent=b[3];if(exponent< -40||exponent>0)return null;
        long prec=NS/(1L<<(-exponent));
        if(!within(stamp(b,16),r.reference,1L)||!within(stamp(b,32),r.t2,1L)||!within(stamp(b,40),r.t3,1L)||
           !within(delay,r.rootDelay,1L)||!within(disp,r.dispersion,1L)||!within(prec,r.precision,1L)||!within(Math.max(0L,r.t4-r.t1-(r.t3-r.t2)),r.rtt,2L))return null;
        long root=(r.rootDelay+1L)/2L+r.dispersion+r.precision+27000000L;
        long pad=(d*100L+999999L)/1000000L+MILLION;
        // Outward rounding; boot timestamp is captured adjacent to m1/w1.
        // Extra 1ms on both sides preserves phase when truncating boot nanos.
        long low=(r.t3-root-pad)/MILLION-1L,high=(r.t2+d+root+pad+MILLION-1L)/MILLION+1L;
        if(low>high||high-low>300L)return null;
        return new NtsTimeLedger.Sample(r.gen,r.uid,r.network,r.w1/MILLION,r.b1/MILLION,low,high,osTime,osElapsed,osWall,osEndElapsed,osEndWall);
    }
}
