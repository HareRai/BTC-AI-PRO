"""Source-mode Java math check. Candidate file itself untouched; no Android runtime."""
from pathlib import Path
import subprocess,tempfile,sys
root=Path(__file__).resolve().parent;s=(root/'NtsTimeLedger.candidate.java').read_text();loc=s.index('/** Conservative local reference ledger.')
h='''class NativeUnionCheck {
    static long n(String[] x,int i){return Long.parseLong(x[i]);}
    static void need(boolean b,String m){if(!b)throw new AssertionError(m);}
    public static void main(String[] args)throws Exception{
        java.util.List<String> lines=java.nio.file.Files.readAllLines(java.nio.file.Path.of(args[0]));
        String[] id=lines.get(0).split("\\t");NtsTimeLedger l=new NtsTimeLedger();l.begin(id[1],id[2]);int samples=0,points=0;long lastRaw=-1,lastLow=0,lastHigh=0;boolean observed=false;
        for(String line:lines.subList(1,lines.size())){
            String[] x=line.split("\\t");
            if(x[0].equals("R")){need(!observed&&x.length==13,"sample shape");NtsTimeLedger.Sample a=new NtsTimeLedger.Sample(id[1],x[1],id[2],n(x,2),n(x,3),n(x,4),n(x,5),n(x,6),n(x,7),n(x,8),n(x,9),n(x,10));need(l.accept(a,new NtsTimeLedger.Point(n(x,11),n(x,12)),id[2]),"actual old sample rejected: "+l.reason());samples++;}
            else {observed=true;need(x.length==7,"point shape");NtsTimeLedger.Point p=new NtsTimeLedger.Point(n(x,1),n(x,2));NtsTimeLedger.Bounds b=l.exactCertifiedPriorResearch(id[1],id[2],p);need(b!=null&&b.low==n(x,5)&&b.high==n(x,6),"Java/Python candidate disagreement "+points);need(b.low<=n(x,3)&&b.high>=n(x,4),"narrowing");if(lastRaw>=0)need(p.elapsed>=lastRaw&&b.low>=lastLow&&b.high>=lastHigh,"projected order");lastRaw=p.elapsed;lastLow=b.low;lastHigh=b.high;points++;}
        }
        need(samples==6&&points==264,"expected exact archived case");need(l.exactCertifiedPriorResearch(id[1],"WRONG",new NtsTimeLedger.Point(1798903492333L,7096976L))==null,"foreign source");l.revoke("test");need(l.exactCertifiedPriorResearch(id[1],id[2],new NtsTimeLedger.Point(1798903492333L,7096976L))==null,"revoked source");System.out.println("JAVA_SOURCE_MODE_GEOMETRY_ONLY samples="+samples+" points="+points+" foreign/revoked refused");
    }
}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'NativeUnionCheck.java';p.write_text(s[:loc]+h+s[loc:]);subprocess.run(['java',str(p),str(root/'actual-terminal-slice.tsv')],check=True)
