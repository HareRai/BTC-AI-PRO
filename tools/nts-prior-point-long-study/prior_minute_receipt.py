"""Reject-only native fixed AND prior-only worker minute receipt comparison.
No raw timestamp alterations, no current publication or decision fallback."""
from interval_study import require,integer,epoch,mono

def _pair(x):
    return type(x) in (tuple,list) and len(x)==2 and all(epoch(y) for y in x) and x[0]<=x[1]
def verify_minute(minute,wall,elapsed,fixed,point,worker,prior,worker_wall):
    require(integer(minute) and epoch(wall) and mono(elapsed) and
            _pair(fixed) and _pair(point) and _pair(worker) and
            type(prior) in (tuple,list) and len(prior)==2 and
            all(integer(x) and x>=0 for x in prior) and prior[0]<=prior[1] and epoch(worker_wall),
            'actual native and prior worker interval shape')
    low,high=prior[0]//1000,(prior[1]+999)//1000
    require(elapsed<=low<=high<=elapsed+2000 and
            abs((worker_wall-wall)-(low-elapsed))<=10 and
            abs((worker_wall-wall)-(high-elapsed))<=10,'original hypothetical endpoints and native handoff')
    a,b=fixed[0]+low-elapsed,fixed[1]+high-elapsed
    require(fixed[0]<=point[0]<=point[1]<=fixed[1] and a<=worker[0]<=worker[1]<=b,
            'prior worker interval escapes actual native fixed')
    require(all(t//60000==minute for t in (*fixed,*point,a,b,*worker,worker_wall,wall)),
            'independent raw/native fixed/prior worker minute disagreement')
    return True
