"""Predeclared research variants. No automatic selection or live configuration writes."""

import math
import random
from dataclasses import replace
from decimal import Decimal as D
from statistics import correlation

from ..analysis.config import DEFAULT as ANALYSIS
from ..strategy.config import DEFAULT, Profile
from .download import DAY
from .metrics import avg, div, performance
from .replay import Replay, run_many

STRESSES = ("fees", "slippage", "funding", "delay", "failure", "targets_first", "volatility")


def windows(c):
    left = c.start
    test = left + c.train * DAY
    while test + c.test * DAY <= c.end:
        yield (left if c.expanding else test - c.train * DAY, test, test + c.test * DAY)
        test += c.stride * DAY


def grid(c):
    lo, hi, step = map(lambda x: D(str(x)), c.grid)
    for j in range(8):
        if lo + j * step <= hi:
            yield lo + j * step


def trial(c, v, label):
    key = c.parameter
    rules = DEFAULT
    analysis = ANALYSIS
    threshold = 0.0
    if key == "rsi":
        analysis = replace(analysis, rsi=int(v))
    elif key == "score":
        threshold = float(v)
    elif key == "targets":
        rules = replace(rules, multiples=tuple(x * float(v) for x in rules.multiples))
    elif key in ("rvol", "buffer"):
        rules = replace(rules, rvol=float(v)) if key == "rvol" else replace(rules, buffer=float(v))
    else:
        p = Profile(**(c.profile.model_dump() | {key: int(v) if key == "minutes" else v}))
        c = c.model_copy(update=dict(profile=p))
    return Replay(c, label, rules, detail=False, threshold=threshold, analysis=analysis)


def split(c):
    n = (c.end - c.start) // 60000
    if n < 5:
        raise ValueError("at least five minutes for splits")
    a, b = c.split or (c.start + int(n * 0.6) * 60000, c.start + int(n * 0.8) * 60000)
    return [(c.start, a), (a, b), (b, c.end)]


def design(c):
    books = [Replay(c)]
    if not c.research:
        return books

    def span(a, b):
        return c.model_copy(update=dict(start=a, end=b))

    for name in c.profile.enabled:
        p = c.profile.model_copy(update=dict(enabled=(name,)))
        books.append(Replay(c.model_copy(update=dict(profile=p)), "single/" + name, detail=False))
    for stress in STRESSES:
        books.append(Replay(c, "stress/" + stress, stress=stress, detail=False))
    for label, (a, b) in zip(("train", "validation", "holdout"), split(c), strict=True):
        books.append(Replay(span(a, b), label, detail=False))
    for j, (start, cutoff, end) in enumerate(windows(c)):
        if j >= 110:
            raise ValueError("window budget")
        books.extend(
            [
                Replay(span(start, cutoff), f"walk/{j}/train", detail=False),
                Replay(span(cutoff, end), f"walk/{j}/test", detail=False),
            ]
        )
    # Grid is frozen ex ante. No ranking or fitting on the holdout.
    for v in grid(c):
        for label, (a, b) in zip(("train", "validation", "holdout"), split(c), strict=True):
            books.append(trial(span(a, b), v, f"grid/{v}/{label}"))
    if sum(x.cfg.end - x.cfg.start for x in books) > DAY * 30000:
        raise ValueError("compute budget")
    return books


def quantiles(items):
    ordered = sorted(items)
    return [ordered[round((len(items) - 1) * p)] for p in (0.05, 0.25, 0.5, 0.75, 0.95)]


def monte(trades, c):
    values = [float(t["net"]) for t in trades]
    n = len(values)
    if n < 2:
        return dict(reason="样本不足", count=n)
    if n * c.simulations > 2000000:
        raise ValueError("simulation budget")
    rng = random.Random(c.seed)
    block = max(2, round(math.sqrt(n)))
    result = {}
    for mode in ("bootstrap", "shuffle", "block"):
        gains = []
        drops = []
        for _ in range(c.simulations):
            if mode == "bootstrap":
                path = rng.choices(values, k=n)
            elif mode == "shuffle":
                path = rng.sample(values, n)
            else:
                path = []
                while len(path) < n:
                    first = rng.randrange(n)
                    path.extend(values[(first + j) % n] for j in range(block))
            initial = float(c.profile.capital)
            cash = peak = initial
            worst = 0.0
            for x in path[:n]:
                cash += x
                peak = max(peak, cash)
                worst = max(worst, 1 - cash / peak)
                if cash <= 0:
                    break
            gains.append(cash / initial - 1)
            drops.append(worst)
        result[mode] = dict(
            returns=quantiles(gains),
            drawdown=quantiles(drops),
            loss=sum(g < 0 for g in gains) / len(gains),
            breach=sum(g >= float(c.drawdown) / 100 for g in drops) / len(gains),
        )
    return result


def credibility(metrics, validation, regimes, quality):
    windows = validation.get("walk", [])
    profitable = [x["return"] > 0 for x in windows]
    evidence = dict(
        authenticity="BingX 事后下载，非当时版本",
        completeness=quality,
        samples=metrics["trades"],
        holdout=validation.get("holdout"),
        regimes=sum(x["trades"] > 0 for x in regimes.values()),
        stable=validation.get("stable"),
        risk_adjusted=metrics["sharpe"],
        drawdown=metrics["max_drawdown"],
        friction=validation.get("stress", {}).get("fees"),
        stress=validation.get("worst_stress"),
        rolling=avg(profitable),
        execution="分钟OHLC保守假设，无盘口队列",
    )
    if not quality or metrics["missing_funding"]:
        status = "数据不完整"
    elif metrics["trades"] < 30:
        status = "样本不足"
    elif metrics["halted"] or metrics["max_drawdown"] >= 0.2:
        status = "风险较高"
    elif not validation.get("holdout"):
        status = "暂不可评估"
    elif not validation["stable"] or profitable and sum(profitable) * 2 < len(windows):
        status = "表现不稳定"
    else:
        status = "证据有限"
    return dict(status=status, evidence=evidence)


def summarize(books):
    c = books[0].cfg
    if not c.research:
        return dict(reason="未选择验证套件")
    returns = {}
    table = {}
    for x in books:
        m, days, _ = performance(x)
        table[x.label] = dict(
            start=x.cfg.start,
            end=x.cfg.end,
            return_rate=m["total_return"],
            drawdown=m["max_drawdown"],
            trades=m["trades"],
            wins=m["wins"],
            losses=m["losses"],
            win_rate=m["win_rate"],
            net=m["net"],
            payoff=m["payoff"],
            fees=m["fees"],
            slippage=m["slippage"],
            funding=m["funding"],
            profit_factor=m["profit_factor"],
            sharpe=m["sharpe"],
            avg_r=m["avg_r"],
            risk_events=m["risk_events"],
            signals=m["signals"],
            ambiguous=m["ambiguous"],
            missing_funding=m["missing_funding"],
            rules=x.p.version,
            indicators=x.analysis.version,
            profile=x.cfg.profile.model_dump(mode="json"),
            score=x.score,
        )
        if x.label.startswith("single/"):
            returns[x.label] = [d["change"] for d in days if d["span"] == DAY]
    pairs = {}
    for a, one in returns.items():
        for b, two in returns.items():
            if a < b:
                good = (
                    len(one) == len(two)
                    and None not in one + two
                    and len(set(one)) > 1
                    and len(set(two)) > 1
                )
                pairs[a + "|" + b] = correlation(one, two) if good else None
    base = table["portfolio"]["return_rate"]
    stresses = {
        k: dict(table["stress/" + k], delta=table["stress/" + k]["return_rate"] - base)
        for k in STRESSES
    }
    walk = []
    for j, (a, b, end) in enumerate(windows(c)):
        segment = table[f"walk/{j}/test"]
        walk.append(
            {
                "frozen": b,
                "start": a,
                "end": end,
                "return": segment["return_rate"],
                "trades": segment["trades"],
                "wins": segment["wins"],
                "win_rate": segment["win_rate"],
                "drawdown": segment["drawdown"],
                "reason": None if segment["trades"] else "无交易",
            }
        )
    values = list(grid(c))
    stable = []
    for a, b in zip(values, values[1:]):
        x, y = [table[f"grid/{v}/validation"] for v in (a, b)]
        if (
            min(x["trades"], y["trades"]) >= 10
            and abs(x["return_rate"] - y["return_rate"]) <= 0.02
            and abs(x["drawdown"] - y["drawdown"]) <= 0.02
        ):
            stable.append([a, b])
    trades = books[0].book.trades
    worst = sorted(float(x["net"]) for x in trades if x["net"] < 0)[: c.streak]
    base_days = performance(books[0])[1]
    # Select extremes only for attribution after the replay, never as a signal input.
    extreme = max(base_days, key=lambda d: abs(d["pnl"]))
    walk_trades = sum(w["trades"] for w in walk)
    walk_wins = sum(w["wins"] for w in walk)
    return dict(
        extreme_account_day=extreme,
        table=table,
        correlation=pairs,
        walk=walk,
        walk_mean=avg([w["return"] for w in walk]),
        walk_trades=walk_trades,
        walk_wins=walk_wins,
        walk_win_rate=div(walk_wins, walk_trades),
        holdout=table["holdout"],
        decay=table["train"]["return_rate"] - table["holdout"]["return_rate"],
        stable=stable,
        stress=stresses,
        worst_stress=min(x["return_rate"] for x in stresses.values()),
        loss_cluster=dict(
            simulated=True,
            count=len(worst),
            change=sum(worst) if worst else None,
            breach=len(worst) >= c.streak,
            return_rate=sum(worst) / float(c.profile.capital) if worst else None,
            drawdown=-sum(worst) / float(c.profile.capital) if worst else None,
        ),
        missing_data="存在缺口则拒绝运行，不构造收益",
        warning="参数候选事先冻结。重复查看样本外结果后重新调参会污染独立性。",
    )


def research(data, c, progress):
    books = design(c)
    for config in dict.fromkeys(b.analysis for b in books):
        cohort = [x for x in books if x.analysis == config]
        run_many(data, cohort, progress)
    return books
