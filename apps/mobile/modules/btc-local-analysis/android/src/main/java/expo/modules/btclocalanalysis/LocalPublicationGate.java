package expo.modules.btclocalanalysis;

import java.math.BigDecimal;
import java.util.List;

/**
 * Pure cumulative guard, following backend/app/strategy/repository.py::publish.
 * This is not the strategy engine or the independent publication validator.
 * Only the original validated decision may reach a future journal integration.
 */
public final class LocalPublicationGate {
    private LocalPublicationGate() {}
    public static final class Limits {
        final BigDecimal budget, notional;
        final int maxActive;
        public Limits(BigDecimal budget, BigDecimal notional, int maxActive) {
            if (budget == null || notional == null || budget.signum() <= 0 ||
                notional.signum() <= 0 || maxActive < 1 || maxActive > 6)
                throw new IllegalArgumentException("风险参数未核实");
            this.budget=budget; this.notional=notional; this.maxActive=maxActive;
        }
    }
    public static final class Plan {
        final String id;
        final long signal, expires;
        final int side;
        final BigDecimal low,high,risk,notional;
        public Plan(String id,long signal,long expires,int side,BigDecimal low,BigDecimal high,
                    BigDecimal risk,BigDecimal notional) {
            if(id==null || id.isEmpty() || signal<=0 || expires<=signal ||
                (side!=1 && side!=-1) || low==null || high==null || risk==null || notional==null ||
                low.signum()<=0 || high.compareTo(low)<0 || risk.signum()<=0 || notional.signum()<=0)
                throw new IllegalArgumentException("策略快照异常");
            this.id=id;this.signal=signal;this.expires=expires;this.side=side;
            this.low=low;this.high=high;this.risk=risk;this.notional=notional;
        }
    }
    /** Returns original repository rejection reason or null. Check within transaction. */
    public static String reject(Plan candidate,List<Plan> active,boolean seenSignal,Limits limits,long at) {
        if (candidate==null || active==null || limits==null) return "风险参数未核实";
        if (candidate.expires<=at || seenSignal) return "重复或过期信号";
        if (active.size()>=limits.maxActive) return "有效策略数量限制";
        BigDecimal total=BigDecimal.ZERO,nominal=BigDecimal.ZERO;
        for (Plan old:active) {
            if(old==null) return "策略快照异常";
            if(old.side!=candidate.side || old.low.max(candidate.low).compareTo(old.high.min(candidate.high))<=0)
                return "方向冲突或区间重合";
            total=total.add(old.risk);
            nominal=nominal.add(old.notional);
        }
        if(total.add(candidate.risk).compareTo(limits.budget)>0 ||
            nominal.add(candidate.notional).compareTo(limits.notional)>0)
            return "相关计划累计超限";
        return null;
    }
}
