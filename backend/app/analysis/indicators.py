"""Causal streaming indicators. Prefixes never read a later sample."""

from decimal import Decimal
from math import fsum, isfinite, log, sqrt

from ..market import STEPS
from .config import DEFAULT


def ratio(a, b):
    return a / b if a is not None and b else None


def mean(values):
    return fsum(values) / len(values)


def sd(values):
    avg = mean(values)
    return sqrt(mean([(x - avg) ** 2 for x in values]))


def index(up, down):
    return 100 * up / (up + down) if up + down else None


class Series:
    def __init__(self, i, cfg=DEFAULT):
        self.cfg = cfg
        self.step = STEPS[i]
        self.data: dict[str, list] = {}
        self.points: list[dict] = []
        self.state: dict[str, float] = {}

    def append(self, row):
        p = self.cfg
        d = self.data
        out: dict = {}

        def put(k, x):
            if x is not None and not isfinite(x):
                raise ValueError("non-finite")
            d.setdefault(k, []).append(x)
            if not k.startswith("_"):
                out[k] = x
            return x

        def tail(k, n):
            a = d[k][-n:]
            return a if len(a) == n and None not in a else []

        def avg(k, n):
            a = tail(k, n)
            return mean(a) if a else None

        def smooth(k, x, n, wilder=False):
            # Seed on the first complete block. A missing value restarts the seed.
            put("_seed" + k, x)
            last = self.state.get(k)
            if x is None:
                self.state.pop(k, None)
                return None
            value = (
                avg("_seed" + k, n)
                if last is None
                else last + (x - last) * (1 / n if wilder else 2 / (n + 1))
            )
            if value is not None:
                self.state[k] = value
            return value

        def change(k, n):
            a = d[k]
            return 100 * (a[-1] / a[-1 - n] - 1) if len(a) > n and a[-1 - n] else None

        def osc(prefix, hi, lo, price, spec):
            n, k, j = spec
            highs, lows = tail(hi, n), tail(lo, n)
            raw = None
            if highs and lows and max(highs) > min(lows):
                raw = 100 * (price - min(lows)) / (max(highs) - min(lows))
            put("_" + prefix, raw)
            put(prefix + "K", avg("_" + prefix, k))
            put(prefix + "D", avg(prefix + "K", j))

        prev = d["close"][-1] if self.points else None
        o, h, low_price, c, v = [float(row[k]) for k in ("open", "high", "low", "close", "volume")]
        if not 0 < low_price <= min(o, c) <= max(o, c) <= h or v < 0:
            raise ValueError("OHLCV")
        tr = (
            h - low_price
            if prev is None
            else max(h - low_price, abs(h - prev), abs(low_price - prev))
        )
        delta = c - prev if prev else 0
        up = h - d["_h"][-1] if prev else 0
        down = d["_l"][-1] - low_price if prev else 0
        tp = (h + low_price + c) / 3
        # Compare decimal price sums before division so ties remain ties.
        total = sum(Decimal(str(row[key])) for key in ("high", "low", "close"))
        flow = total - d["_total"][-1] if prev else None
        d.setdefault("_total", []).append(total)
        for field, x in zip(
            ("time", "_h", "_l", "close", "volume", "_tp", "_pv"),
            (row["time"], h, low_price, c, v, tp, tp * v),
            strict=True,
        ):
            put(field, x)
        for n in p.sma:
            put(f"sma{n}", avg("close", n))
        for n in p.ema:
            put(f"ema{n}", smooth(f"e{n}", c, n))
        fast, slow, signal = p.macd
        a = smooth("fast", c, fast)
        b = smooth("slow", c, slow)
        line = put("macd", a - b if b is not None else None)
        sig = put("signal", smooth("signal", line, signal))
        put("hist", line - sig if sig is not None else None)
        gain = smooth("gain", max(delta, 0) if prev else None, p.rsi, True)
        loss = smooth("loss", max(-delta, 0) if prev else None, p.rsi, True)
        rsi = put("rsi", index(gain, loss) if gain is not None else None)
        osc("stoch", "_h", "_l", c, p.stoch)
        osc("stochRsi", "rsi", "rsi", rsi, p.stoch_rsi)
        # KDJ uses the 9-bar RSV with a recursive 1/3 update, seed 50.
        highest, lowest = tail("_h", 9), tail("_l", 9)
        k = j = None
        if highest and max(highest) > min(lowest):
            raw = 100 * (c - min(lowest)) / (max(highest) - min(lowest))
            k = (2 * self.state.get("k", 50) + raw) / 3
            j = (2 * self.state.get("d", 50) + k) / 3
            self.state.update(k=k, d=j)
        put("kdjK", k)
        put("kdjD", j)
        put("kdjJ", 3 * k - 2 * j if k is not None and j is not None else None)
        put("roc", change("close", p.roc))
        prices = tail("_tp", p.cci)
        cci = None
        if prices:
            mid = mean(prices)
            cci = ratio(tp - mid, 0.015 * mean([abs(x - mid) for x in prices]))
        put("cci", cci)
        atr = put("atr", smooth("atr", tr, p.atr, True))
        put("atrPct", 100 * atr / c if atr is not None else None)
        # DMI starts with the first pair, unlike the standalone ATR.
        base = smooth("tr", tr if prev else None, p.adx, True)
        plus = smooth("plus", (up if up > down and up > 0 else 0) if prev else None, p.adx, True)
        minus = smooth(
            "minus", (down if down > up and down > 0 else 0) if prev else None, p.adx, True
        )
        pos = put("plusDI", 100 * plus / base if base else None)
        neg = put("minusDI", 100 * minus / base if base else None)
        dx = 100 * abs(pos - neg) / (pos + neg) if pos is not None and pos + neg else None
        put("adx", smooth("adx", dx, p.adx, True))
        width = smooth("stATR", tr, p.super_period, True)
        st = direction = None
        if width is not None:
            high = (h + low_price) / 2 + p.multiplier * width
            low = (h + low_price) / 2 - p.multiplier * width
            if "upper" in self.state and prev is not None:
                upper, lower = self.state["upper"], self.state["lower"]
                if prev <= upper:
                    high = min(high, upper)
                if prev >= lower:
                    low = max(low, lower)
                direction = 1 if c > high else -1 if c < low else self.state["direction"]
            else:
                direction = 1 if c >= (h + low_price) / 2 else -1
            self.state.update(upper=high, lower=low, direction=direction)
            st = low if direction == 1 else high
        put("supertrend", st)
        put("superDir", direction)
        closes = tail("close", p.bb)
        center = put("bbMid", mean(closes) if closes else None)
        band = p.deviations * sd(closes) if closes else None
        put("bbHigh", center + band if closes else None)
        put("bbLow", center - band if closes else None)
        put("bbWidth", 200 * band / center if band is not None else None)
        put("percentB", (c - center + band) / (2 * band) if band else None)
        put("_log", log(c / prev) if prev else None)
        returns = tail("_log", p.hv)
        put("hv", 100 * sd(returns) * sqrt(365 * 86400000 / self.step) if returns else None)
        for n in p.volumes:
            put(f"vol{n}", avg("volume", n))
        baseline = tail("volume", p.volumes[0] + 1)
        put("rvol", ratio(v, mean(baseline[:-1])) if baseline else None)
        put("volumeRoc", change("volume", p.volume_roc))
        obv = (d["obv"][-1] if prev else 0) + (v if delta and delta > 0 else -v if delta else 0)
        put("obv", obv)
        put("_positive", None if flow is None else tp * v if flow > 0 else 0)
        put("_negative", None if flow is None else tp * v if flow < 0 else 0)
        buy, sell = tail("_positive", p.mfi), tail("_negative", p.mfi)
        put("mfi", index(fsum(buy), fsum(sell)) if buy else None)
        put("vwap", ratio(avg("_pv", p.vwap), avg("volume", p.vwap)))
        self.points.append(out)
        return out
