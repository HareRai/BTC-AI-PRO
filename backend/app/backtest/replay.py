"""One-minute execution. At an equal boundary the closed minute precedes next open."""

from collections import Counter
from decimal import Decimal as D

from ..analysis.config import DEFAULT as ANALYSIS
from ..archive import boundary
from ..strategy.config import DEFAULT
from ..strategy.continuity import invalidation
from ..strategy.lifecycle import advance
from ..strategy.signals import detect
from .clock import Clock, gate, select
from .data import MINUTE, SETTLE
from .ledger import Ledger, liquid, outside


class Replay:
    def __init__(
        self,
        cfg,
        label="portfolio",
        rules=DEFAULT,
        stress="",
        detail=True,
        threshold=0,
        analysis=ANALYSIS,
    ):
        self.cfg = cfg
        self.label = label
        self.p = rules
        self.analysis = analysis
        self.score = threshold
        self.book = Ledger(cfg, stress, detail)
        self.orders: list = []
        self.history: list = []
        self.blocked: Counter = Counter()
        self.count: Counter = Counter()
        self.seen: set = set()
        self.curve: list = []
        self.last_volume = D(0)
        self.missing_funding = 0
        self.invalid: Counter = Counter()
        self.regimes: Counter = Counter()

    def cancel(self, at, o, reason, expired=False):
        o.update(state="已过期" if expired else "已失效", reason=reason, updated=at)
        self.orders.remove(o)
        self.count["expired" if expired else "invalid"] += 1
        self.invalid[o["regime"]] += 1
        self.book.event(at, "cancel", o["ticket"]["id"], reason=reason)

    def active(self):
        return bool(self.orders or self.book.positions)

    def decide(self, a, price, signals, reason, generate=True):
        at = a["as_of"]
        f = a["frames"]
        market = f["4h"]["market_regime"]
        self.regimes[market] += 1
        if not reason and max(x["volatility"]["rank"] for x in f.values()) * 100 >= float(
            self.cfg.profile.max_rank
        ):
            reason = "超过用户波动上限"
        b = self.book
        for x in b.positions:
            invalid = reason or invalidation(x["ticket"], f, self.p)
            if invalid and not x["invalid"]:
                x["invalid"] = invalid
                self.invalid[x["regime"]] += 1
                b.event(at, "invalidate", x["id"], reason=invalid)
        for o in self.orders.copy():
            t = o["ticket"]
            invalid = reason or invalidation(t, f, self.p)
            if at >= t["expires"]:
                self.cancel(at, o, "到期", True)
            elif invalid:
                self.cancel(at, o, invalid)
            elif "ready" not in o:
                frame = f["5m"]
                bar = {
                    **frame["candles"][-1],
                    **frame["indicators"],
                    "trend": frame["trend"]["direction"],
                }
                state = advance(dict(t, entered=o["updated"]), o["state"], at, price, price, bar)
                if state == "已失效":
                    self.cancel(at, o, "偏离或止损")
                elif state != o["state"]:
                    o.update(state=state, updated=at)
                    b.event(at, "lifecycle", t["id"], state=state)
                    if state == "入场条件满足":
                        o["ready"] = at + (self.cfg.delay + int(b.stress == "delay")) * MINUTE
        if not generate:
            return
        if reason:
            self.blocked[reason] += 1
            return
        enabled = [s for s in signals if s["name"] in self.cfg.profile.enabled]
        if not enabled:
            self.blocked["无候选"] += 1
            return
        self.count["signals"] += len(enabled)
        for s in enabled:
            b.event(at, "signal", s["name"], signal=s, regime=market)
        if b.halted or at < b.cool:
            self.blocked["账户暂停"] += len(enabled)
            return
        plan, deny = select(a, enabled, self.cfg.profile, self.p, price, self.score, self.analysis)
        if not plan:
            self.blocked[deny] += len(enabled)
            return
        active = [o["ticket"] for o in self.orders] + [x["ticket"] for x in b.positions]
        # Same signal-time uniqueness as strategy.repository.publish.
        identity = plan["signal"]
        if (
            identity in self.seen
            or len(active) >= self.cfg.profile.max_active
            or any(
                t["side"] != plan["side"]
                or max(plan["plan"]["low"], t["plan"]["low"])
                <= min(t["plan"]["high"], plan["plan"]["high"])
                for t in active
            )
        ):
            self.blocked["重复、冲突或持仓上限"] += 1
            return
        if sum(t["risk"]["stop_loss"] for t in [plan, *active]) > self.cfg.profile.budget or sum(
            t["risk"]["notional"] for t in [plan, *active]
        ) > min(self.cfg.profile.notional, self.cfg.profile.capital * self.cfg.profile.leverage):
            self.blocked["累计预算"] += 1
            return
        self.seen.add(identity)
        self.count["valid"] += 1
        kind = self.cfg.order
        if kind == "auto":
            kind = {"市价参考": "market", "限价区间": "limit"}.get(plan["mode"], "trigger")
        order = dict(
            ticket=plan,
            kind=kind,
            state="等待入场",
            updated=at,
            regime=market,
            atr=D(str(f["15m"]["indicators"]["atr"])),
        )
        self.orders.append(order)
        self.history.append(order)
        b.event(at, "order", plan["id"], kind_model=kind, signal=plan["signal"])

    def minute(self, t, bar, rates):
        b = self.book
        end = t + MINUTE
        o, h, low, c, volume = bar
        exposed = bool(b.positions)
        # Separate known opening checks from outcomes observable only at close.
        ready = []
        capacity = self.last_volume
        for order in self.orders.copy():
            plan = order["ticket"]
            if t >= plan["expires"]:
                self.cancel(t, order, "到期", True)
            elif outside(plan, o, o):
                self.cancel(t, order, "开盘越界")
            elif order.get("ready", self.cfg.end) <= t:
                order["volume"] = capacity
                estimate = b.estimate(order, o)
                order["reserved_qty"] = estimate["qty"] if estimate else D(0)
                if estimate:
                    capacity = max(D(0), capacity - estimate["qty"] * 100 / self.cfg.participation)
                ready.append((order, estimate))
        used = D(0)
        if len(ready) > 1:
            ready.sort(key=lambda pair: (pair[1] or {}).get("phase") != "open")
        for order, _ in ready:
            if b.enter(t, order, bar, used):
                used += b.positions[-1]["qty"]
                self.orders.remove(order)
                order.update(state="模拟成交", updated=end)
                self.count["filled"] += 1
            else:
                self.count["unfilled_minutes"] += 1
                if order.get("ambiguity"):
                    self.cancel(end, order, "入场与撤单顺序不明，保守撤单")
                elif order["kind"] == "market":
                    self.cancel(end, order, "市价模型未成交")
        exposed = exposed or bool(b.positions)
        b.exposure += int(exposed)
        for x in b.positions.copy():
            b.manage(end, x, bar, x["entry_minute"] == t)
        for pending in self.orders.copy():
            if outside(pending["ticket"], h, low):
                self.cancel(end, pending, "分钟区间破坏计划")
        self.last_volume = volume if liquid(volume) else D(0)
        rate = rates.get(end) if self.cfg.funding == "historical" else None
        if rate is not None:
            b.settle(end, c, rate)
        elif end % SETTLE == 0:
            if self.cfg.funding == "historical":
                self.missing_funding += 1
                b.event(end, "missing_funding", exposed=bool(b.positions))
            else:
                b.settle(end, c, self.cfg.scenario_rate / 100)
        stopped = b.limit(end, c)
        final = end == self.cfg.end
        if final or stopped:
            for pending in self.orders.copy():
                self.cancel(end, pending, "区间结束" if final else "风控")
            for x in b.positions.copy():
                if final:
                    if not liquid(volume):
                        raise ValueError("期末无成交量，无法确认剩余持仓退出")
                    b.leave(end, x, c, "window_end")
                else:
                    x["invalid"] = "账户风控"
        ac = b.account(c)
        if not self.curve:
            self.curve.append(dict(at=t, equity=b.initial, mark=o, margin=D(0)))
        if exposed and self.curve[-1]["at"] < t:
            # Sparse comparison books still need the exact last flat peak.
            self.curve.append(dict(at=t, equity=self.curve[-1]["equity"], mark=o, margin=D(0)))
        if b.detail or exposed or b.positions or end % 3600000 == 0 or final:
            self.curve.append(dict(at=end, mark=c, **ac))
        if b.positions or exposed:
            b.event(end, "equity", **ac)
        if final:
            b.reconcile()


def run_many(snapshot, books, progress=lambda *a: None):
    start = min(x.cfg.start for x in books)
    end = max(x.cfg.end for x in books)
    snapshot.check(start, end)
    config = books[0].analysis
    if any(b.analysis != config for b in books):
        raise ValueError("mixed indicators")
    progress("指标预热中", 0)
    clock = Clock(snapshot, start, config)
    clock.advance(start)
    for j, t in enumerate(range(start, end, MINUTE)):
        at = t + MINUTE
        if j % 120 == 0:
            progress("回测执行中", j, t, len(books[0].book.trades))
        bar = snapshot.rows["1m"][t]
        due = []
        for b in books:
            if b.cfg.start <= t < b.cfg.end:
                b.minute(t, bar, snapshot.rates)
                generate = boundary(b.cfg.cadence, at) == at
                if at < b.cfg.end and (generate or b.active()):
                    due.append((b, generate))
        if not due:
            continue
        clock.advance(at)
        a = clock.analysis()
        choices: dict = {}
        for b, generate in due:
            if b.p not in choices:
                reason = gate(a, b.p, config)
                choices[b.p] = ([], reason) if reason else (detect(a, b.p), None)
            b.decide(a, bar[3], *choices[b.p], generate)
    return books
