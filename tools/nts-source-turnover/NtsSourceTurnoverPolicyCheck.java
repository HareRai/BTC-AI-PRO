package expo.modules.btclocalanalysis;
/** Synthetic policy only. Original wire reconnect policy is not changed. */
public final class NtsSourceTurnoverPolicyCheck {
    static void need(boolean b,String s){if(!b)throw new AssertionError(s);}
    static NtsSourceTurnoverPolicy.Plan p(NtsSourceTurnoverPolicy.Kind k,int used,long now,long rate,long quota,boolean a,boolean b,boolean c,boolean d,boolean e,boolean f){return NtsSourceTurnoverPolicy.plan(k,used,now,rate,quota,a,b,c,d,e,f);}
    public static void main(String[] args){
        long n=10000L;for(NtsSourceTurnoverPolicy.Kind k:NtsSourceTurnoverPolicy.Kind.values()){
            NtsSourceTurnoverPolicy.Plan x=p(k,0,n,0L,0L,true,true,true,true,true,true);need(x!=null&&x.notBefore==n+300000L,"original minimum quiet");
            need(x.take(x.notBefore,true,0,0)&&!x.take(x.notBefore,true,0,0),"one use");
            x=p(k,0,n,400000L,0L,true,true,true,true,true,true);need(x.notBefore==n+400000L,"rate cooldown honored");
            need(!x.take(x.notBefore-1,true,0,0)&&!x.take(x.notBefore,true,0,0),"early take consumed");
            need(p(k,1,n,0,0,true,true,true,true,true,true)==null,"one bounded study renewal");
            for(int i=0;i<6;i++){boolean[] b={true,true,true,true,true,true};b[i]=false;need(p(k,0,n,0,0,b[0],b[1],b[2],b[3],b[4],b[5])==null,"cleanup barrier "+i);}
            x=p(k,0,n,0L,0L,true,true,true,true,true,true);need(!x.take(x.notBefore,true,1,0),"live rate refused");
            x=p(k,0,n,0L,0L,true,true,true,true,true,true);need(!x.take(x.notBefore+10001,true,0,0),"late take refused");
        }
        need(RollingReconnectPolicy.plan(RollingReconnectPolicy.Cause.TERMINAL,0,n,0,0)==null,"old terminal remains non-wire");
        System.out.println("SYNTHETIC_SOURCE_TURNOVER_POLICY_PASS separate new epoch and original cooldown retained");
    }
}
