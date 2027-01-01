"""Only classify an exact simultaneous original close + funding rollover.
No readiness, retry, request, decision, risk override, or time authority."""
from app.archive import boundary
from risk_inputs import FIELDS

def allowed_upper_needs(workers,bound,periods,needs):
    if not periods or type(needs) is not list or not all(type(x) is str for x in needs):
        return False
    expected={'period:'+k for k in periods}
    if len(needs)==len(expected) and set(needs)==expected:
        return True # exact previous market-only wait
    if len(needs)!=len(expected)+1 or set(needs)!=expected|{'risk:premiumIndex'}:
        return False
    lo,hi=bound
    a,b=workers
    try:
        x,y=a.risk.observed['premiumIndex'],b.risk.observed['premiumIndex']
        if x[0]!=a.observation.generation or y[0]!=b.observation.generation or x[0]!=y[0] or x[2]!=y[2]:
            return False
        f=x[2]['nextFundingTime']
        # The additional need must come from the same actual immutable
        # accepted funding rollover, not a speculative or merely stale input.
        if type(f) is not int or not lo<f<=hi or f!=boundary('1m',hi):
            return False
        if not 0<=lo-x[1]<=FIELDS['premiumIndex'] or not 0<=hi-y[1]<=FIELDS['premiumIndex']:
            return False
        if a.refresh_needs(lo)!=[] or b.refresh_needs(hi)!=needs:
            return False
        return True
    except (TypeError,ValueError,KeyError,AttributeError,IndexError):
        return False
