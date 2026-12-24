import expo.modules.btclocalanalysis.LocalPublicationGate;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;

public final class LocalPublicationGateCheck {
    private static final long AT=1796083237000L;
    private static LocalPublicationGate.Plan plan(String text) {
        String[] p=text.split(",");
        if(p.length!=8)throw new AssertionError(text);
        return new LocalPublicationGate.Plan(p[0],Long.parseLong(p[1]),Long.parseLong(p[2]),Integer.parseInt(p[3]),
            new BigDecimal(p[4]),new BigDecimal(p[5]),new BigDecimal(p[6]),new BigDecimal(p[7]));
    }
    public static void main(String[] args)throws Exception{
        int n=0,passed=0,denied=0;
        for(String line:Files.readAllLines(Path.of(args[0]),StandardCharsets.UTF_8)){
            String[] d=line.split("\t",-1);
            if(d.length!=5)throw new AssertionError(line);
            ArrayList<LocalPublicationGate.Plan> active=new ArrayList<>();
            if(!d[1].isEmpty())for(String p:d[1].split(";"))active.add(plan(p));
            LocalPublicationGate.Limits limits=new LocalPublicationGate.Limits(new BigDecimal("100"),new BigDecimal("1000"),Integer.parseInt(d[3]));
            String actual=LocalPublicationGate.reject(plan(d[0]),active,"1".equals(d[2]),limits,AT);
            String result=actual==null?"OK":actual;
            if(!result.equals(d[4]))throw new AssertionError("case "+n+": expected "+d[4]+" actual "+result);
            if(actual==null)passed++;else denied++;
            n++;
        }
        if(LocalPublicationGate.reject(null,new ArrayList<>(),false,null,AT)==null)throw new AssertionError("missing profile");
        System.out.println("Exact native Java/original Python gate parity: "+n+" cases; "+passed+" accepted / "+denied+" denied. Missing config blocked.");
    }
}
