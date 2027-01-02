"""Isolated native immutable proof-slice overlay; never modifies tracked app."""
import pathlib,sys,hashlib,subprocess
original=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
prior=pathlib.Path(sys.argv[3])
subprocess.run([sys.executable,str(prior/'prepare_native_prior.py'),str(original),str(out)],check=True)
p=out/'NtsTimeLedger.java';s=p.read_text()
def replace(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
replace('    private final ArrayList<Activation> certified=new ArrayList<>();',
'''    private final ArrayList<Activation> certified=new ArrayList<>();
    // Separate research-only history of already ACCEPTED native sample
    // objects. Does not extend original live reference age/history or add
    // a new source. If exhausted, disable research only.
    private final ArrayList<Activation> acceptedSliceResearch=new ArrayList<>();
    private Object sliceEpochResearch;
    private boolean sliceDisabledResearch;''')
replace('this.generation=generation;this.network=network;this.revoked=false;failure="warming reference";',
'''this.generation=generation;this.network=network;this.revoked=false;failure="warming reference";
        sliceEpochResearch=new Object();sliceDisabledResearch=false;''')
replace('receipts.clear();all.clear();certified.clear();latest=null;',
'''receipts.clear();all.clear();certified.clear();acceptedSliceResearch.clear();sliceEpochResearch=null;sliceDisabledResearch=true;latest=null;''')
replace('all.removeIf(q->m-q.point.elapsed>180000L);certified.removeIf(q->m-q.sample.point.elapsed>180000L);\n        return true;',
'''all.removeIf(q->m-q.point.elapsed>180000L);certified.removeIf(q->m-q.sample.point.elapsed>180000L);
        if(!sliceDisabledResearch){
            if(acceptedSliceResearch.size()>=365){acceptedSliceResearch.clear();sliceDisabledResearch=true;}
            else acceptedSliceResearch.add(new Activation(s,observed));
        }
        return true;''')
marker='    synchronized Bounds current(Point p,String network){'
add='''    /** Internal sealed prior evidence. Owner and its native epoch object
     * must remain live; replay is private and cannot certify current time.
     * Generated only by the owner ledger from exact already accepted rows.
     * Never call with JS-supplied sample, clock or market data. */
    final class AcceptedSliceResearch {
        private final Object epochIdentity;
        private final NtsTimeLedger detached;
        final int first,count;
        final Point captured;
        private AcceptedSliceResearch(Object identity,NtsTimeLedger replay,int first,int count,Point captured){
            epochIdentity=identity;detached=replay;this.first=first;this.count=count;this.captured=captured;
        }
        private boolean validOwner(){return !revoked&&!sliceDisabledResearch&&sliceEpochResearch==epochIdentity;}
        Bounds point(Point p){
            synchronized(NtsTimeLedger.this){
                return validOwner()?detached.exactCertifiedPriorResearch(generation,network,p):null;
            }
        }
        Bounds[] sameEarliest(Point lo,Point hi){
            synchronized(NtsTimeLedger.this){
                return validOwner()?detached.sameCertifiedPriorResearch(generation,network,lo,hi):null;
            }
        }
    }
    synchronized AcceptedSliceResearch sealAcceptedSliceResearch(String g,String n,int first,int count,Point captured){
        if(!generationActive(g,n)||sliceDisabledResearch||sliceEpochResearch==null||
            first<0||count>365||count!=acceptedSliceResearch.size()||count-first<3||count-first>12||captured==null||!captured.equals(lastObserved))return null;
        // The actual native caller must separately validate the ORIGINAL fixed
        // proof at captured; this read-only snapshot does not move original now.
        NtsTimeLedger replay=new NtsTimeLedger();replay.begin(g,n);
        for(int i=first;i<count;i++){
            Activation a=acceptedSliceResearch.get(i);
            if(a.delivered.elapsed>captured.elapsed||a.delivered.wall>captured.wall||!replay.accept(a.sample,a.delivered,n))return null;
        }
        if(replay.current(captured,n)==null)return null;
        return new AcceptedSliceResearch(sliceEpochResearch,replay,first,count,captured);
    }
'''
replace(marker,add+marker);p.write_text(s)
