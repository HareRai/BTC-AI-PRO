"""Research-only pure-Java overlay. Exact original production sources remain untouched."""
import hashlib, pathlib, sys
root=pathlib.Path(sys.argv[1])
out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
ledger=(root/'NtsTimeLedger.java').read_bytes()
fixed=(root/'NtsFixedSessionStudy.java').read_bytes()
assert hashlib.sha256(ledger).hexdigest()=='ac57b15ab9e3b773e5b6908be25efc7181e297f634f4a10e30d9cbf9c9a61485'
assert hashlib.sha256(fixed).hexdigest()=='a9e32134cf5e4e03f55398e0b2c8a0b858c83117681b8d0e8926e2a26030a0e0'
marker=b'    synchronized Bounds current(Point p,String network){'
addition=b'''    // Research only: caller must already possess a CURRENT verified fixed
    // batch whose exact native points are checked separately. These methods
    // never accept or manufacture receipts or grant readiness.
    synchronized Bounds exactCertifiedPriorResearch(String g,String n,Point p){
        return generationActive(g,n)?prior(p,true):null;
    }
    synchronized Bounds[] sameCertifiedPriorResearch(String g,String n,Point lo,Point hi){
        if(!generationActive(g,n)||lo==null||hi==null||!epoch(lo.wall)||!epoch(hi.wall)
           ||!elapsed(lo.elapsed)||!elapsed(hi.elapsed)||lo.wall!=hi.wall||
           hi.elapsed<lo.elapsed||hi.elapsed-lo.elapsed>20L)return null;
        for(int i=certified.size()-1;i>=0;i--){
            Activation a=certified.get(i);
            // Strict prior delivery at the EARLIEST hypothesis; never select
            // a new sample just because it was delivered before the later one.
            if(a.delivered.elapsed<lo.elapsed&&a.delivered.wall<=lo.wall){
                Bounds b0=a.sample.at(lo),b1=a.sample.at(hi);
                return b0==null||b1==null?null:new Bounds[]{b0,b1};
            }
        }
        return null;
    }
'''
assert ledger.count(marker)==1
(out/'NtsTimeLedger.java').write_bytes(ledger.replace(marker,addition+marker))
fm=b'        // Only previously verified raw coordinates, no invented/future points.'
fi=b"""        // Research map must contain the complete originally verified point set.
        boolean matchesPointsResearch(List<NtsTimeLedger.Point> supplied){
            return supplied!=null&&!supplied.isEmpty()&&supplied.size()<=8192&&
                points.equals(new HashSet<>(supplied))&&last.equals(supplied.get(supplied.size()-1));
        }
"""
gm=b'    synchronized boolean revoked(){return revoked;}'
gi=b"""    // Identity of the actual ledger object, not merely coinciding strings.
    synchronized boolean ownsNativePriorResearch(NtsTimeLedger expected,String g,String n,long s){
        return !revoked&&ledger==expected&&session==s&&generation.equals(g)&&network.equals(n)
            &&ledger.generationActive(g,n);
    }
"""
assert fixed.count(fm)==1 and fixed.count(gm)==1
(out/'NtsFixedSessionStudy.java').write_bytes(fixed.replace(fm,fi+fm).replace(gm,gi+gm))
