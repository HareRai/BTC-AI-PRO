"""Performance uses UTC close-to-close returns and net completed trades."""

import math
from datetime import UTC, datetime
from decimal import Decimal as D
from statistics import mean, stdev

from .download import DAY
from .ledger import execution, floor_lots


def div(a, b):
    return float(a) / float(b) if b else None


def avg(items):
    return float(mean(items)) if items else None


def losses(amounts):
    return float(min([0, *amounts]))


def streak(items, sign):
    current = best = 0
    for v in items:
        current = current + 1 if v * sign > 0 else 0
        best = max(best, current)
    return best


def drawdown(points):
    peak = points[0]["equity"]
    since = points[0]["at"]
    worst = absolute = 0.0
    duration = recovery = 0
    trough = None
    dipping = False
    for row in points:
        t, v = row["at"], row["equity"]
        if v >= peak:
            if v > peak or t > since:
                if trough is not None and not recovery:
                    recovery = t - trough
                if dipping:
                    duration = max(duration, t - since)
            peak, since = v, t
            dipping = False
        else:
            dipping = True
            duration = max(duration, t - since)
        diff = peak - v
        ratio = div(diff, peak) or 0
        if ratio > worst:
            worst = ratio
            trough = t
            recovery = 0
        absolute = max(absolute, float(diff))
        row["drawdown"] = ratio
    return dict(
        max_drawdown=worst,
        drawdown_amount=absolute,
        duration_ms=duration,
        recovery_ms=recovery or None,
    )


def trade_stats(trades):
    net = [t["net"] for t in trades]
    positive = [x for x in net if x > 0]
    negative = [x for x in net if x < 0]
    rs = [float(x["r"]) for x in trades]
    curve = [dict(at=0, equity=D(0))]
    for x in trades:
        curve.append(dict(at=x["closed"], equity=curve[-1]["equity"] + x["net"]))
    return dict(
        trades=len(net),
        wins=len(positive),
        losses=len(negative),
        win_rate=div(len(positive), len(net)),
        avg_win=avg(positive),
        avg_loss=avg(negative),
        profit_factor=div(sum(positive), -sum(negative)),
        payoff=div(avg(positive) or 0, -(avg(negative) or 0)) if positive else None,
        profit=sum(positive),
        loss=sum(negative),
        net=sum(net),
        expectancy=avg(net),
        worst_trade=losses(net),
        max_wins=streak(net, 1),
        max_losses=streak(net, -1),
        avg_hold_ms=avg([x["closed"] - x["entered"] for x in trades]),
        avg_r=avg(rs),
        sum_r=sum(rs),
        max_r=max(rs, default=None),
        min_r=min(rs, default=None),
        costs=sum(x["cost"] for x in trades),
        closed_drawdown_amount=drawdown(curve)["drawdown_amount"],
    )


def periods(points, monthly=False):
    result = {}
    for row in points[1:]:
        label = datetime.fromtimestamp((row["at"] - 1) / 1000, UTC).strftime(
            "%Y-%m" if monthly else "%Y-%m-%d"
        )
        result[label] = row
    previous = points[0]
    bars = []
    for key, row in result.items():
        v = row["equity"] - previous["equity"]
        bars.append(
            dict(
                label=key,
                pnl=v,
                change=div(v, previous["equity"]) if previous["equity"] > 0 else None,
                span=row["at"] - previous["at"],
            )
        )
        previous = row
    return bars


def performance(replay):
    cfg = replay.cfg
    b = replay.book
    points = replay.curve
    daily = periods(points)
    monthly = periods(points, True)
    changes = [x["change"] for x in daily if x["span"] == DAY and x["change"] is not None]
    gross = sum(x["gross"] for x in b.trades)
    costs = {k: sum(x[k] for x in b.trades) for k in ("fees", "slippage", "funding")}
    stats = trade_stats(b.trades)
    assert abs(b.initial + gross - sum(costs.values()) - b.balance) < D("1e-10")
    n = (cfg.end - cfg.start) / DAY
    c = replay.count
    ann = None
    if n >= 30 and b.balance > 0:
        power = math.log(float(b.balance / b.initial)) * 365 / n
        if power < 700:
            ann = math.expm1(power)
    vol = stdev(changes) if len(changes) > 1 else None
    drift = avg(changes)
    downside = math.sqrt(mean([min(x, 0) ** 2 for x in changes])) if len(changes) > 1 else None
    dd = drawdown(points)
    stats.update(dd)
    stats.update(
        initial=b.initial,
        equity=b.balance,
        gross=gross,
        **costs,
        total_return=div(b.balance - b.initial, b.initial),
        annual=ann,
        avg_day=avg([x["pnl"] for x in daily]),
        avg_month=avg([x["pnl"] for x in monthly]),
        worst_day=losses([x["pnl"] for x in daily]),
        worst_month=losses([x["pnl"] for x in monthly]),
        volatility=vol * math.sqrt(365) if vol is not None else None,
        sharpe=div((drift or 0) * math.sqrt(365), vol),
        sortino=div((drift or 0) * math.sqrt(365), downside),
        calmar=div(ann, dd["max_drawdown"]) if ann is not None else None,
        signals=c["signals"],
        valid=c["valid"],
        filtered=c["signals"] - c["valid"],
        orders=len(replay.history),
        fills=b.fills,
        filled=c["filled"],
        fill_rate=div(c["filled"], len(replay.history)),
        invalid_rate=div(c["invalid"], c["valid"]),
        expired_rate=div(c["expired"], c["valid"]),
        risk_events=b.risk_hits,
        halted=b.halted,
        exposure=b.exposure / (n * 1440),
        peak_use=b.peak_use,
        ambiguous=sum(t["ambiguous"] for t in b.trades),
        ambiguity_events=b.ambiguities,
        cancelled_ambiguous=b.cancel_first,
        liquidity_rejections=b.illiquid,
        illiquid_position_minutes=b.deferred,
        conflicts=replay.blocked["多空候选冲突"],
        missing_funding=replay.missing_funding,
        liquidations=None,
    )
    stats["unavailable"] = {
        k: (
            "未模拟交易所强平"
            if k == "liquidations"
            else "回撤未恢复或未发生"
            if k == "recovery_ms"
            else "不足30天或权益非正"
            if k == "annual"
            else "无交易、样本不足或分母为零"
        )
        for k, v in stats.items()
        if v is None
    }
    return stats, daily, monthly


def groups(r):
    names = [
        "上涨趋势市场",
        "下跌趋势市场",
        "横盘震荡市场",
        "高波动扩张市场",
        "低波动收缩市场",
        "趋势转换待确认",
        "极端波动市场",
        "数据不足或异常",
    ]
    return dict(
        regime={
            k: dict(
                **trade_stats([x for x in r.book.trades if x["regime"] == k]),
                invalidations=r.invalid[k],
                observations=r.regimes[k],
            )
            for k in names
        },
        side={str(d): trade_stats([x for x in r.book.trades if x["side"] == d]) for d in (1, -1)},
        strategy={
            name: trade_stats([t for t in r.book.trades if t["name"] == name])
            for name in r.cfg.profile.enabled
        },
    )


def benchmarks(r, snapshot):
    start, end = r.cfg.start, r.cfg.end
    initial = r.book.initial
    first = r.curve[0]["mark"]
    last = r.curve[-1]["mark"]
    price = initial * last / first
    result = dict(
        cash=initial, price_only=price, perpetual=None, reason="缺历史资金费或需要波动滑点预热"
    )
    if not snapshot.check(start, end)["missing_settlements"] and r.cfg.slip_model != "volatility":
        buy = execution(r.cfg, first, 1, 0)
        sell = execution(r.cfg, last, -1, 0)
        fee = r.cfg.profile.fee / 100
        q = floor_lots(initial / (buy * (1 + fee)))
        funding = sum(
            snapshot.rows["1m"][t - 60000][3] * rate * q
            for t, rate in snapshot.rates.items()
            if start < t <= end
        )
        if q and q * buy >= 2:
            result.update(
                perpetual=initial + q * (sell - buy - fee * (sell + buy)) - funding,
                funding=funding,
                qty=q,
                reason="1倍等名义，成交价代理，未模拟强平",
            )
    return result
