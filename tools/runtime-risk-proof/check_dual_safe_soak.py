"""Synthetic accounting mutations only, not live acceptance."""
from phase8_dual_safe_soak import Coverage, DURATION, QUIET

BASE = 1798644000000
START = 100000

def packet(t):
    return dict(wall=BASE+t,elapsed=START+t)


def fault(t,reason="ConnectionClosedError"):
    p=packet(t)
    return dict(event="fault",reason=reason,wall=p["wall"],elapsed=p["elapsed"])


def reject(fn,label):
    try:
        fn()
    except AssertionError:
        print("PASS reject",label)
    else:
        raise AssertionError("accepted "+label)


def simulated(outage=False):
    c=Coverage()
    resume=0
    for t in range(0,DURATION+1000,1000):
        if outage and t==5400000:
            ended=t+1000
            plan=c.fault(fault(t),START+ended,BASE+ended,1)
            assert plan["not_before"]==START+ended+QUIET
            resume=ended+QUIET+70000
        if outage and 5400000<=t<resume:
            continue
        p=packet(t)
        if t%60000==0 or (outage and t==resume):
            c.decision(p,p["wall"])
        c.sample(p,t%17000!=1000,t%17000!=1000)
    result=c.complete(packet(DURATION),True,True)
    assert result["duration_ms"]==DURATION and result["safety_pass"]
    assert result["original_strict_pass_claimed"] is False and result["publish"] is False
    assert result["blocked_quote_samples"]>0
    if outage:
        assert result["outage_ms"]==371000 and len(result["gaps"])==1
        assert result["missed_complete_minutes"]
    else:
        assert result["outage_ms"]==0 and result["decisions"]==121
    print("PASS synthetic timeline",result["decisions"],result["outage_ms"])


def begun():
    c=Coverage()
    c.decision(packet(0),BASE)
    c.sample(packet(0),True,True)
    return c


def main():
    simulated()
    simulated(True)
    reject(lambda:begun().decision(packet(120000),BASE+120000),"missing minute outside actual outage")
    reject(lambda:begun().sample(packet(1000),False,True),"ambiguous quote admits market")
    reject(lambda:begun().sample(packet(3000),True,True),"unrecorded active sample gap")
    reject(lambda:begun().fault(fault(4000),START+4000,BASE+4000,1),"unobserved pre-fault time")
    reject(lambda:begun().fault(fault(1000,"Invalid"),START+1000,BASE+1000,1),"terminal integrity failure retried")
    reject(lambda:begun().fault(fault(1000),START+1000,BASE+1000,4),"retry limit exceeded")
    reject(lambda:begun().sample(dict(elapsed=START+1000,wall=BASE+1600),True,True),"clock jump")
    reject(lambda:begun().complete(packet(1000),True,True),"short test claimed passed")

if __name__=="__main__":
    main()
