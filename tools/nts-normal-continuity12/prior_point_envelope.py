"""Local isolated research, not shipping: immutable per-point prior-only
source bounds while retaining the original fixed conservative containment
check. No market inputs select time coordinates; no later callback tightens
an earlier bound, and no prior raw timestamp is re-timed. Must separately
validate the entire original two-endpoint runtime and actual native path.
"""
from interval_study import require
from projection_study import Point,build_hull

class PriorPointEnvelope:
    CAP=200000 # bounded local research, fail closed rather than discard old proof
    def __init__(self,fixed):
        self.fixed=fixed;self.generation=fixed.generation;self.session=fixed.session;self.origin=fixed.origin
        self._points={};self._pairs=set();self.revoked=False
    def revoke(self):
        self.revoked=True;self._points.clear();self._pairs.clear()
    @property
    def low(self):return self.at(self.origin)[0]
    @property
    def high(self):return self.at(self.origin)[1]
    @property
    def wall(self):return self.origin.wall
    @property
    def elapsed(self):return self.origin.elapsed
    @property
    def lower_utc(self):return self.low
    @property
    def upper_utc(self):return self.high
    def at(self,p):
        require(not self.revoked and type(p) is Point and p in self._points,'exact previously verified native point required')
        return self._points[p]
    def coordinates(self,wall,elapsed):return self.at(Point(wall,elapsed))
    def verify(self,session,points,refs):
        try:
            require(not self.revoked and session==self.session,'retired independent point owner')
            # retain the independent native fixed reference continuity guard.
            self.fixed.verify(session,points,refs)
            new={}
            for p in points:
                # build_hull chooses latest independently certified receipt
                # actually available at p; its own interval + explicit drift,
                # NOT an intersection or a fitted market timestamp.
                h=build_hull([p],refs,self.generation);b=(h.low,h.high)
                # Isolated future-owner study: union latest and immediately preceding
                # independently corroborated, still-fresh prior anchor only. No
                # future receipt or fitted market time; original fixed guard below.
                available=[i for i,r in enumerate(refs) if r.available(p)]
                if len(available)>=4:
                    try:
                        old=build_hull([p],refs[:available[-1]],self.generation)
                    except ValueError:
                        old=None
                    if old is not None:b=(min(b[0],old.low),max(b[1],old.high))
                outer=self.fixed.at(p)
                require(outer[0]<=b[0]<=b[1]<=outer[1],'prior source outside fixed containment')
                if p in self._points:require(self._points[p]==b,'changed previously mapped timestamp')
                new[p]=b
            require(self.origin in self._points or self.origin in new,'missing immutable original start point')
            require(len(set(self._points)|set(new))<=self.CAP,'point proof capacity')
            self._points.update(new);self._pairs.update(new.values())
            return True
        except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError):
            self.revoke();raise

    def exact_pair(self,low,high):
        return not self.revoked and (low,high) in self._pairs
    def observed_range(self,lo,hi,refs):
        """An ambiguous worker instant uses only source evidence already
        available at the EARLIEST possible instant, including its drift
        over the entire possible range. A delivery between endpoints cannot
        narrow the earlier instant; an independently verified wider exact
        endpoint may only widen the result. Keep exact raw point maps separate."""
        require(not self.revoked and lo in self._points and hi in self._points and
                lo.wall==hi.wall and 0<=hi.elapsed-lo.elapsed<=20,'unproved worker interval')
        prior=[r for r in refs if r.available(lo)]
        # These are two hypotheses of ONE observed WebView instant, not
        # two chronological raw wall observations. The original guard has
        # already checked each against the same actual raw cutoff (<=10ms
        # each, therefore <=20ms interval). Independently verify each point
        # with the SAME prior-only source receipts, and take their union in
        # one origin coordinate. Never retime, choose or tighten an endpoint.
        a=build_hull([lo],prior,self.generation)
        b=build_hull([hi],prior,self.generation)
        d=hi.elapsed-lo.elapsed
        l=min(a.low,b.low-d,self.at(lo)[0]);u=max(a.high+d,b.high,self.at(hi)[1])
        require(self.fixed.at(lo)[0]<=l<=self.at(lo)[0] and
                self.at(hi)[1]<=u<=self.fixed.at(hi)[1],
                'worker interval future narrowing or fixed escape')
        return l,u
