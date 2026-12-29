package expo.modules.btclocalanalysis;
public final class RollingReconnectCheck{
    static final long NOW=500000L;
    static int passed;
    static void check(boolean ok,String label){
        if(!ok)throw new AssertionError(label);passed++;System.out.println("PASS "+label);
    }
    static RollingReconnectPolicy.Plan plan(RollingReconnectPolicy.Cause c,int used,long rate,long quota){
        return RollingReconnectPolicy.plan(c,used,NOW,rate,quota);
    }
    public static void main(String[] args){
        var wire=RollingReconnectPolicy.Cause.WIRE_ENDED;
        var terminal=RollingReconnectPolicy.Cause.TERMINAL;
        for(int i=0;i<3;i++){
            var p=plan(wire,i,0,0);
            check(p!=null&&p.attempt==i+1&&p.notBefore-NOW==(300000L<<i),"retry "+(i+1)+" conservative increasing quiet interval");
        }
        check(plan(wire,3,0,0)==null,"bounded retry count");
        check(plan(terminal,0,0,0)==null,"terminal evidence fault cannot retry");
        check(plan(wire,0,1000000,0).notBefore==NOW+1000000,"exchange rate cooldown extends wait, not gate");
        check(plan(wire,0,0,1500000).notBefore==NOW+1500000,"exchange quota wait respected");
        check(plan(wire,0,Long.MAX_VALUE,0)==null,"unbounded cooldown stops");
        var p=plan(wire,0,0,0);
        check(!p.take(p.notBefore-1,true,0,0)&&!p.take(p.notBefore,true,0,0),"early callback consumes opportunity");
        p=plan(wire,0,0,0);
        check(!p.take(p.notBefore,false,0,0),"background/profile/generation mismatch sends no request");
        p=plan(wire,0,0,0);p.cancel();
        check(!p.take(p.notBefore,true,0,0),"explicit stop consumes retry");
        p=plan(wire,0,0,0);
        check(!p.take(p.notBefore+10001,true,0,0),"late callback cannot acquire stale intent");
        p=plan(wire,0,0,0);
        check(!p.take(p.notBefore,true,1,0)&&!p.take(p.notBefore,true,0,0),"new rate restriction prevents retry");
        p=plan(wire,0,0,0);
        check(!p.take(p.notBefore,true,0,1),"new quota restriction prevents retry");
        p=plan(wire,0,0,0);
        check(p.take(p.notBefore,true,0,0)&&!p.take(p.notBefore,true,0,0),"only one fresh acquisition authorized");
        for(var reason:ClosedPairPolicy.Reason.values()){
            var c=RollingReconnectPolicy.cause(reason,false);
            boolean transientRead=reason==ClosedPairPolicy.Reason.NETWORK||reason==ClosedPairPolicy.Reason.RATE_LIMIT||reason==ClosedPairPolicy.Reason.QUOTA_WAIT;
            check((c!=terminal)==transientRead,"explicit read failure class "+reason);
        }
        check(RollingReconnectPolicy.cause(ClosedPairPolicy.Reason.CANCELLED,true)==wire,"cancelled REST after explicit wire end can renew");
        check(RollingReconnectPolicy.cause(ClosedPairPolicy.Reason.RESPONSE,true)==terminal,"wire end cannot override malformed response");
        System.out.println("rolling reconnect policy checks: "+passed);
    }
}
