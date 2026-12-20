"""Linear BTC-USDT cash ledger. All charges signed as costs in USDT."""

from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D

from ..strategy.config import MIN_VALUE, STEP, TICK

ZERO = D(0)


def floor_lots(q):
    return q.quantize(STEP, rounding=ROUND_FLOOR)


def execution(cfg, price, side, atr, multiplier=1):
    model = cfg.slip_model
    x = cfg.slip_size or cfg.profile.slip
    slip = {
        "percent": price * x / 100,
        "bps": price * x / 10000,
        "fixed": x,
        "volatility": atr * x / 100,
    }[model] * multiplier
    out = (price + side * slip).quantize(TICK, rounding=ROUND_CEILING if side > 0 else ROUND_FLOOR)
    if out <= 0:
        raise ValueError("invalid simulated execution")
    return out


def entry_price(order, bar):
    t = order["ticket"]
    p = t["plan"]
    side = t["side"]
    o, h, low, _, _ = bar
    level = p["entry"]
    if (o - p["stop"]) * side <= 0 or abs(o - D(str(t["anchor"]))) > p["deviation"]:
        return None
    if order["kind"] == "market":
        return o
    if order["kind"] == "limit":
        if not bar[4]:
            return None
        # Require strict penetration. Ledger.enter distinguishes resting and marketable orders.
        return level if (low < level if side > 0 else h > level) else None
    if bar[4] and (h >= level if side > 0 else low <= level):
        return max(o, level) if side > 0 else min(o, level)
    return None


class Ledger:
    def __init__(self, cfg, stress="", detail=True):
        self.cfg = cfg
        self.stress = stress
        self.detail = detail
        self.initial = self.balance = cfg.profile.capital
        self.positions: list = []
        self.trades: list = []
        self.events: list = []
        self.seq = 0
        self.fills = 0
        self.consecutive = 0
        self.peak = self.initial
        self.peak_use = ZERO
        self.risk_hits = 0
        self.halted = False
        self.cool = 0
        self.day = None
        self.exposure = 0

    def event(self, at, kind, key="", **info):
        self.seq += 1
        if self.detail:
            self.events.append(
                dict(seq=self.seq, at=at, kind=kind, key=key, source="历史模拟", **info)
            )

    def account(self, mark):
        floating = sum(((mark - x["entry"]) * x["side"] * x["left"] for x in self.positions), ZERO)
        nominal = sum((mark * x["left"] for x in self.positions), ZERO)
        margin = nominal / self.cfg.profile.leverage
        equity = self.balance + floating
        return dict(
            balance=self.balance,
            unrealized=floating,
            realized=self.balance - self.initial,
            equity=equity,
            margin=margin,
            free=equity - margin,
            notional=nominal,
        )

    def price(self, ref, side, atr, maker=False, limit=None):
        if maker:
            return ref
        multiple = 2 if self.stress in ("slippage", "volatility") else 1
        paid = execution(self.cfg, ref, side, atr, multiple)
        if limit is not None and (paid - limit) * side > 0:
            return limit
        return paid

    def fill(self, at, x, qty, ref, buy, maker, reason):
        old = self.balance
        costfactor = 2 if self.stress == "fees" else 1
        limit = x.get("entry_limit") if reason == "entry" else None
        price = self.price(ref, buy, x["atr"], maker, limit)
        fee = price * qty * (self.cfg.maker if maker else self.cfg.profile.fee) * costfactor / 100
        slip = (price - ref) * qty * buy
        gross = ZERO if reason == "entry" else (ref - x["reference"]) * qty * x["side"]
        if reason == "entry":
            x["entry"] = price
        else:
            x["left"] -= qty
            x["exit_value"] += price * qty
            move = (price - x["entry"]) * x["side"]
            x["mfe"] = max(x["mfe"], move)
            x["mae"] = min(x["mae"], move)
        change = -fee if reason == "entry" else (price - x["entry"]) * qty * x["side"] - fee
        self.balance += change
        x["gross"] += gross
        x["fees"] += fee
        x["slippage"] += slip
        x["net"] += change
        self.fills += 1
        self.event(
            at,
            "fill",
            x["id"],
            reason=reason,
            side=buy,
            qty=qty,
            price=price,
            reference=ref,
            maker=maker,
            fee=fee,
            slippage=slip,
            change=change,
            before=old,
            balance=self.balance,
            left=x["left"],
        )

    def enter(self, at, order, bar):
        ref = entry_price(order, bar)
        if ref is None or self.stress == "failure":
            return False
        t = order["ticket"]
        cfg = self.cfg
        d = t["side"]
        p = cfg.profile
        plan = t["plan"]
        limit = ref if order["kind"] == "limit" else None
        maker = limit is not None and (bar[0] - ref) * d > 0
        if limit is not None and not maker:
            # Marketable at the open. Model taker cost within the hard limit.
            ref = bar[0]
        atr = order["atr"]
        paid = self.price(ref, d, atr, maker, limit)
        stop = self.price(plan["stop"], -d, atr)
        first = self.price(plan["targets"][0], -d, atr)
        # Cap size by both the original conservative plan and current available funds.
        fee = max(p.fee, cfg.maker) * (2 if self.stress == "fees" else 1)
        unit = (paid - stop) * d + (paid + stop) * fee / 100 + paid * p.funding / 100
        target_net = (first - paid) * d - (paid + first) * fee / 100 - paid * p.funding / 100
        ac = self.account(ref)
        capital = min(ac["equity"], self.balance)
        room = min(p.notional, capital * p.leverage * cfg.utilization / 100) - ac["notional"]
        budget = min(p.cap, capital * p.risk / 100) - sum(x["initial_risk"] for x in self.positions)
        if (
            unit <= 0
            or target_net < p.min_rr * unit
            or abs(paid - D(str(t["anchor"]))) > plan["deviation"]
            or capital <= 0
            or len(self.positions) >= p.max_active
            or (paid - plan["targets"][0]) * d >= 0
            or (paid - plan["stop"]) * d <= 0
            or (paid - ref) * d > plan["deviation"]
        ):
            return False
        # Participation uses *previous* closed volume, never the future bar's total to size.
        cap = order["volume"] * cfg.participation / 100
        qty = floor_lots(
            min(
                t["risk"]["quantity"],
                cap,
                room / (paid * (1 + p.leverage * fee / 100)),
                budget / unit,
            )
        )
        parts = [floor_lots(qty * n / 100) for n in p.shares[:2]]
        parts.append(qty - sum(parts))
        if (
            qty < STEP
            or min(paid, stop) * qty < MIN_VALUE
            or any(
                n < STEP or n * r < MIN_VALUE for n, r in zip(parts, plan["targets"], strict=True)
            )
        ):
            return False
        x = dict(
            id=t["id"],
            name=t["name"],
            side=d,
            signal=t["signal"],
            version=t["config"],
            entered=at,
            regime=order["regime"],
            qty=qty,
            left=qty,
            atr=atr,
            reference=ref,
            entry_limit=limit,
            stop=plan["stop"],
            targets=plan["targets"],
            parts=parts,
            leg=0,
            exit_value=ZERO,
            initial_risk=unit * qty,
            gross=ZERO,
            fees=ZERO,
            slippage=ZERO,
            funding=ZERO,
            net=ZERO,
            mfe=ZERO,
            mae=ZERO,
            ambiguous=False,
            invalid=None,
            ticket=t,
        )
        self.fill(at, x, qty, ref, d, maker, "entry")
        self.positions.append(x)
        self.peak_use = max(self.peak_use, self.account(paid)["margin"] / capital)
        self.event(
            at,
            "position",
            x["id"],
            qty=qty,
            price=paid,
            partial=qty < t["risk"]["quantity"],
            cancelled=t["risk"]["quantity"] - qty,
        )
        return True

    def settle(self, at, mark, rate):
        for x in self.positions:
            debit = mark * x["left"] * x["side"] * rate
            if self.stress == "funding":
                debit += abs(debit) + mark * x["left"] * D("0.0001")
            before = self.balance
            self.balance -= debit
            x["funding"] += debit
            x["net"] -= debit
            self.event(
                at,
                "funding",
                x["id"],
                rate=rate,
                mark_proxy=mark,
                before=before,
                change=-debit,
                balance=self.balance,
            )

    def leave(self, at, x, price, why, qty=None):
        self.fill(at, x, qty or x["left"], price, -x["side"], False, why)
        if not x["left"]:
            self.positions.remove(x)
            x.pop("ticket")
            x.update(
                exit=price,
                exit_average=x["exit_value"] / x["qty"],
                closed=at,
                reason=why,
                r=x["net"] / x["initial_risk"],
                cost=x["fees"] + x["slippage"] + x["funding"],
            )
            if abs(x["gross"] - x["cost"] - x["net"]) > D("1e-12"):
                raise ArithmeticError("trade reconciliation")
            self.trades.append(x)
            self.consecutive = self.consecutive + 1 if x["net"] < 0 else 0
            self.event(at, "trade", x["id"], reason=why, net=x["net"])

    def manage(self, at, x, bar, new=False):
        o, h, low, c, _ = bar
        d = x["side"]
        loss = low if d > 0 else h
        gain = h if d > 0 else low
        stopped = (loss - x["stop"]) * d <= 0
        hits = [v for v in x["targets"][x["leg"] :] if (gain - v) * d >= 0]
        if (stopped and hits) or (new and (hits or stopped)) or len(hits) > 1:
            x["ambiguous"] = True
            self.event(at, "ambiguous", x["id"], stop=stopped, targets=len(hits), entry=new)
        # Bounds of the candle are not fills or guaranteed post-entry excursions.
        if not new and not hits and not stopped:
            x["mfe"] = max(x["mfe"], (gain - x["entry"]) * d)
            x["mae"] = min(x["mae"], (loss - x["entry"]) * d)
        gap = (o - x["stop"]) * d <= 0
        if stopped and (gap or new or self.stress != "targets_first"):
            self.leave(at, x, o if gap else x["stop"], "gap_stop" if gap else "stop")
            return
        if not new:
            for target in hits:
                j = x["leg"]
                x["leg"] += 1
                self.leave(at, x, target, "tp" + str(j + 1), x["parts"][j])
        if stopped and x["left"]:
            self.leave(at, x, x["stop"], "stop")
        elif (
            x["left"]
            and self.cfg.margin == "isolated"
            and (loss - x["entry"]) * d <= -x["entry"] / self.cfg.profile.leverage
        ):
            self.leave(at, x, c, "isolated_risk")

    def limit(self, at, price):
        ac = self.account(price)
        equity = ac["equity"]
        if equity > 0:
            self.peak_use = max(self.peak_use, ac["margin"] / equity)
        self.peak = max(equity, self.peak)
        day = at // 86400000
        if self.day is None:
            self.day = day
            self.opening = self.initial
        if self.halted:
            return True
        hard = (
            equity <= 0
            or (self.peak - equity) * 100 >= self.peak * self.cfg.drawdown
            or ac["free"] < 0
        )
        daily = (self.opening - equity) * 100 >= self.opening * self.cfg.daily
        if day != self.day:
            self.day, self.opening = day, equity
        if at < self.cool and not hard:
            return True
        if hard or daily or self.consecutive >= self.cfg.streak:
            self.risk_hits += 1
            self.halted = hard
            self.cool = at + self.cfg.cooldown * 60000
            self.consecutive = 0
            self.event(at, "risk", halted=hard, cool=self.cool)
            return True
        return False

    def reconcile(self):
        if self.positions or abs(
            self.balance - self.initial - sum(x["net"] for x in self.trades)
        ) > D("1e-10"):
            raise ArithmeticError("account reconciliation")
        balance = self.initial
        for e in self.events:
            if "change" in e:
                balance += e["change"]
                if balance != e["balance"]:
                    raise ArithmeticError("journal reconciliation")
        if self.detail and balance != self.balance:
            raise ArithmeticError("closing balance")
