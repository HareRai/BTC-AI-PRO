package expo.modules.btclocalanalysis;
public final class BracketWindowPolicyCheck {
    static final long BASE=1798446600000L;
    static int checks;
    static void check(boolean v,String why){checks++;if(!v)throw new AssertionError(why);}
    static final class Fake implements CaptureBracketSession.Clock{
        long w=BASE,m=1000000;int sleep;boolean freeze,step;
        public long wall(){return w;}public long elapsed(){return m;}
        public void sleep(long d){sleep++;if(!freeze){w+=d+(step?11:0);m+=d;}}
    }
    public static void main(String[]args)throws Exception{
        for(int i=0;i<300000;i+=113){
            long w=BASE+i,wait=BracketWindowPolicy.waitMillis(w);
            check(wait>=0&&wait<=BracketWindowPolicy.MAX_WAIT,"wait bounds");
            long phase=Math.floorMod(w+wait,300000L);
            check(phase>=2000&&300000-phase>BracketWindowPolicy.RESERVE,"reserved full market");
            check(BracketWindowPolicy.waitMillis(w+wait)==0,"no second wait");
        }
        check(BracketWindowPolicy.waitMillis(-1)==-1,"bad epoch");
        Fake f=new Fake();check(BracketWindowPolicy.await(f,()->true,()->true),"initial settle");check(f.m==1002000,"actual sleep");
        f=new Fake();f.w=BASE+171500L;check(BracketWindowPolicy.await(f,()->true,()->true),"late safe wait");
        check(f.w==BASE+302000L,"next boundary");
        f=new Fake();f.w=BASE+250000L;final Fake x=f;
        check(!BracketWindowPolicy.await(f,()->x.sleep<2,()->true),"cancel during wait");
        check(f.sleep==2,"not continued");
        f=new Fake();f.freeze=true;check(!BracketWindowPolicy.await(f,()->true,()->true),"frozen clock");check(f.sleep==600,"bounded loop");
        f=new Fake();f.step=true;check(!BracketWindowPolicy.await(f,()->true,()->true),"clock jump");
        System.out.println("BracketWindowPolicy: "+checks+" checks passed (synthetic scheduling only)");
    }
}
