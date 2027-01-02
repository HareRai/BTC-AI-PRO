package org.btcaipro.rollinglab;

/** Actual startup race reproduction, purely test-side. */
public final class StableNetworkWindowCheck {
    static void check(boolean passed,String name){if(!passed)throw new AssertionError(name);}
    public static void main(String[] args){
        String cell="101 validated=true wifi=false cell=true",wifi="102 validated=true wifi=true cell=false";
        StableNetworkWindow w=new StableNetworkWindow();
        check(!w.observe(0,cell),"one shell default not enough");
        check(!w.observe(250,"none"),"target UID unexpectedly no default");
        check(!w.observe(500,"102 validated=false wifi=true cell=false"),"not validated");
        check(!w.observe(750,wifi),"first actual stable sample");
        for(long t=1000;t<10749;t+=250)check(!w.observe(t,wifi),"consecutive samples before expiry");
        check(!w.observe(10749,wifi),"9999ms still denied");
        check(w.observe(10750,wifi),"10000ms exact");
        check(!w.observe(11000,cell),"network identity change restarts");
        check(!w.observe(11500,"none"),"default lost");
        check(!w.observe(12000,wifi),"new default cannot borrow time");
        check(!w.observe(11999,wifi),"monotonic rollback");
        check(!w.observe(12000,wifi),"rollback starts new window");
        for(long t=12250;t<21999;t+=250)check(!w.observe(t,wifi),"fresh consecutive samples");
        check(!w.observe(21999,wifi),"fresh 9999ms reject");
        check(w.observe(22000,wifi),"fresh ten second window");
        check(!w.observe(22250,"102 validated=true wifi=false cell=true"),"transport changed");
        check(!w.observe(23000,"none validated=true wifi=true cell=false"),"fake identity fails");
        StableNetworkWindow sparse=new StableNetworkWindow();
        check(!sparse.observe(0,wifi),"first sample");
        check(!sparse.observe(10000,wifi),"no observations during ten seconds is not stability");
        System.out.println("StableNetworkWindow: 17 named checks plus consecutive samples passed; no-default/cell/Wi-Fi transition, validation, exact duration, generation, sampling gap and rollback.");
    }
}
