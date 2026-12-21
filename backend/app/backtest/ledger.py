"""Linear BTC-USDT cash ledger. All charges signed as costs in USDT."""

from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D

from ..strategy.config import MIN_VALUE, STEP, TICK
from .data import MINUTE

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


def liquid(volume):
    return (
        volume is not None
        and (volume if isinstance(volume, D) else D(volume)).is_finite()
        and volume > 0
    )


def entry_price(order, bar):
    """Reference conditional on evidence in the completed execution minute."""
    ticket = order["ticket"]
    plan, side = ticket["plan"], ticket["side"]
    o, high, low, _, volume = bar
    if not liquid(volume) or outside(ticket, o, o):
        return None
    if order["kind"] == "market":
        return o
    level = plan["entry"]
    if order["kind"] == "limit":
        return level if (low < level if side > 0 else high > level) else None
    if high >= level if side > 0 else low <= level:
        return max(o, level) if side > 0 else min(o, level)
    return None


def outside(ticket, high, low):
    anchor = D(str(ticket["anchor"]))
    plan = ticket["plan"]
    stopped = low <= plan["stop"] if ticket["side"] > 0 else high >= plan["stop"]
    return stopped or max(abs(high - anchor), abs(low - anchor)) > plan["deviation"]


def barriers(plan, side, bar, leg=0):
    _, high, low, _, _ = bar
    loss, gain = (low, high) if side > 0 else (high, low)
    stopped = (loss - plan["stop"]) * side <= 0
    hits = [v for v in plan["targets"][leg:] if (gain - v) * side >= 0]
    return stopped, hits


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
        self.ambiguities = self.cancel_first = self.illiquid = self.deferred = 0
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
            entry_phase=x["entry_phase"],
            entry_minute=x["entry_minute"],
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

    def estimate(self, order, opening):
        """Only opening information and the previous minute's participation budget."""
        t = order["ticket"]
        cfg, d, p, plan = self.cfg, t["side"], self.cfg.profile, t["plan"]
        if outside(t, opening, opening) or not liquid(order["volume"]):
            return None
        kind, level = order["kind"], plan["entry"]
        limit = level if kind == "limit" else None
        # At equality the limit still requires subsequent strict penetration.
        maker = limit is not None and (opening - level) * d >= 0
        delayed = maker or (kind == "trigger" and (opening - level) * d < 0)
        ref = level if delayed else opening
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
            return None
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
            return None
        return dict(
            qty=qty,
            parts=parts,
            ref=ref,
            paid=paid,
            unit=unit,
            capital=capital,
            limit=limit,
            maker=maker,
            phase="intrabar" if delayed else "open",
        )

    def ambiguous(self, at, key, decision, **facts):
        self.ambiguities += 1
        self.cancel_first += int(decision == "cancel_first")
        self.event(at, "ambiguous", key, decision=decision, **facts)
        return dict(at=at, decision=decision, **facts)

    def enter(self, at, order, bar, used=ZERO):
        t = order["ticket"]
        end = at + MINUTE
        estimate = self.estimate(order, bar[0])
        qty = order.get("reserved_qty", estimate["qty"] if estimate else ZERO)
        phase = estimate["phase"] if estimate else None
        order.update(estimated_qty=qty, entry_phase=phase, checked_at=end)
        reason = None
        if (
            at >= t["expires"]
            or at < order.get("ready", at)
            or order.get("ambiguity")
            or order.get("state") in ("已失效", "已过期", "模拟成交")
        ):
            reason = "outside_order_time"
        elif not liquid(bar[4]) or bar[4] < qty + used:
            self.illiquid += 1
            reason = "no_liquidity"
        elif (
            not estimate
            or estimate["qty"] != qty
            or self.stress == "failure"
            or entry_price(order, bar) is None
        ):
            reason = "not_executable"
        if reason:
            self.event(
                end,
                "unfilled",
                t["id"],
                reason=reason,
                minute=at,
                volume=bar[4] if liquid(bar[4]) or bar[4] == 0 else None,
                model=order["kind"],
                side=t["side"],
                estimated_qty=qty,
                entry_phase=phase,
            )
            order["last_rejection"] = reason
            return False

        plan, d = t["plan"], t["side"]
        stopped, hits = barriers(plan, d, bar)
        collision = phase == "intrabar" and outside(t, bar[1], bar[2])
        conflicts = []
        if collision:
            # Both paths fit the bar. Never remove an attainable stop loss
            # merely because a cancellation could have occurred first.
            decision = "entry_then_stop" if stopped else "cancel_first"
            event = self.ambiguous(
                end,
                t["id"],
                decision,
                minute=at,
                entry_phase=phase,
                model=order["kind"],
                entry=True,
                cancel=True,
                stop=stopped,
                targets=len(hits),
                side=d,
                level=plan["entry"],
                anchor=t["anchor"],
                deviation=plan["deviation"],
                high=bar[1],
                low=bar[2],
            )
            order["ambiguity"] = event
            if not stopped:
                return False
            conflicts.append(event)
        ref, paid = estimate["ref"], estimate["paid"]
        x = dict(
            id=t["id"],
            name=t["name"],
            side=d,
            signal=t["signal"],
            version=t["config"],
            entered=end,
            entry_minute=at,
            entry_phase=phase,
            ambiguities=conflicts,
            deferred_exits=0,
            regime=order["regime"],
            qty=qty,
            left=qty,
            atr=order["atr"],
            reference=ref,
            entry_limit=estimate["limit"],
            stop=plan["stop"],
            targets=plan["targets"],
            parts=estimate["parts"],
            leg=0,
            exit_value=ZERO,
            initial_risk=estimate["unit"] * qty,
            gross=ZERO,
            fees=ZERO,
            slippage=ZERO,
            funding=ZERO,
            net=ZERO,
            mfe=ZERO,
            mae=ZERO,
            ambiguous=bool(conflicts),
            invalid=None,
            ticket=t,
        )
        self.fill(end, x, qty, ref, d, estimate["maker"], "entry")
        self.positions.append(x)
        self.peak_use = max(self.peak_use, self.account(paid)["margin"] / estimate["capital"])
        self.event(
            end,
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
        stopped, hits = barriers(x, d, bar, x["leg"])
        if not liquid(bar[4]):
            self.deferred += 1
            x["deferred_exits"] += 1
            if stopped:
                x["invalid"] = x["invalid"] or "无成交量时触及止损"
                x["stop_deferred"] = True
            self.event(
                at,
                "illiquid_position",
                x["id"],
                stop=stopped,
                targets=len(hits),
                risk_exit=bool(x["invalid"]),
                decision="defer",
            )
            return
        if x.get("stop_deferred"):
            price = min(o, x["stop"]) if d > 0 else max(o, x["stop"])
            self.leave(at, x, price, "deferred_stop")
            return
        if x["invalid"]:
            self.leave(at, x, o, "risk_exit")
            return
        gap = (o - x["stop"]) * d <= 0
        if ((stopped and hits) or (new and (hits or stopped)) or len(hits) > 1) and not (
            new and x["ambiguities"] and x["ambiguities"][-1]["decision"] == "entry_then_stop"
        ):
            if stopped:
                decision = (
                    "stop_first"
                    if gap or new or self.stress != "targets_first"
                    else "targets_first"
                )
            else:
                decision = "ignore_entry_targets" if new else "scale_out"
            x["ambiguous"] = True
            x["ambiguities"].append(
                self.ambiguous(
                    at,
                    x["id"],
                    decision,
                    stop=stopped,
                    targets=len(hits),
                    entry=new,
                    entry_phase=x["entry_phase"],
                    side=d,
                    cancel=False,
                    minute=at - MINUTE,
                )
            )
        # Bounds of the candle are not fills or guaranteed post-entry excursions.
        if not new and not hits and not stopped:
            x["mfe"] = max(x["mfe"], (gain - x["entry"]) * d)
            x["mae"] = min(x["mae"], (loss - x["entry"]) * d)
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
