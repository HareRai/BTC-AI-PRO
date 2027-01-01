"""Offline study of bounded overlapping native prior-receipt slices.
Fresh raw authenticated receipts originate in the private native provider.
Sanitized replay cannot independently authenticate NTS packets, and this
does not grant market, risk or strategy readiness. Keep source chain
single generation and fixed owner; revoked state cannot be reopened.
"""
import hashlib,json
from interval_study import require,integer
from rolling_native_receipt_study import evidence

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

class RollingReferenceChain:
    def __init__(self,market_session):
        require(integer(market_session) and market_session>0,'native market session')
        self.market_session=market_session;self.generation=None;self.network=None;self.finished=False
        self.last_index=-1;self.accepted_pairs={};self.uid_index={};self.header=None;self.last_delivery=None
    def revoke(self):
        self.finished=True;self.accepted_pairs.clear();self.uid_index.clear()
    def accept(self,market_session,first,rows,clocks):
        """Only a contiguous exact overlap of prior validated slice is valid.
        First slice begins at index zero; later slices cannot skip the last
        previously accepted index or change any previously accepted actual receipt, including one from
        an earlier slice needed by a later exact REST request coordinate.
        Remember only bounded fingerprints of the entire original generation;
        the submitted proof still contains at most 12 real sample receipts.
        Full source raw audit is separate; proof slice is bounded <=12
        accepted receipts plus exact native start/verified TLS record.
        """
        if self.finished:return None
        try:
            require(market_session==self.market_session and integer(first),'different market owner')
            g,net,refs=evidence(rows,clocks,require_bracket=True,first_index=first,expected_declared=365,max_samples=12)
            header=digest(rows[:2]);newlast=first+len(refs)-1
            if self.generation is None:
                require(first==0,'first source slice must start at zero')
                self.generation=g;self.network=net;self.header=header
            else:
                require(g==self.generation and net==self.network and header==self.header,'different NTS source or network')
                require(first<=self.last_index<=newlast,'source slice gap, reversal, or missing overlap')
            pairs={}
            for i,r in enumerate(refs):
                index=first+i
                fingerprint=digest([rows[2+2*i],rows[3+2*i],clocks[i]])
                old=self.accepted_pairs.get(index)
                if index<=self.last_index:require(old==fingerprint,'changed or removed prior source evidence')
                else:
                    require(r.uid not in self.uid_index,'duplicate native UID across prior slices')
                    if self.last_delivery is not None:
                        elapsed,wall=self.last_delivery
                        require(r.delivered>elapsed and r.delivered_wall>=wall and abs((r.delivered_wall-wall)-(r.delivered-elapsed))<=10,'cross-slice native delivered coordinate')
                    self.uid_index[r.uid]=index
                    self.last_delivery=(r.delivered,r.delivered_wall)
                pairs[index]=fingerprint
            require(len(self.uid_index)<=365,'bounded isolated source count')
            self.accepted_pairs.update(pairs)
            require(len(self.accepted_pairs)==len(self.uid_index)==newlast+1<=365,'bounded exact source fingerprint history')
            self.last_index=newlast
            return refs
        except (ValueError,TypeError,KeyError,IndexError,AttributeError,ArithmeticError,UnicodeError):
            self.revoke();return None
