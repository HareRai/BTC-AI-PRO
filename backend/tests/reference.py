"""Independent batch reference for default parameters, standard library only."""

import math
from fractions import Fraction
from statistics import fmean, pstdev


def reference(rows, step):
    h, lows, c, v = ([float(r[k]) for r in rows] for k in ("high", "low", "close", "volume"))
    n = len(c)

    def rolling(a, w, op=fmean):
        return [
            None if j < w or None in a[j - w : j] else op(a[j - w : j]) for j in range(1, n + 1)
        ]

    def exp(a, w, wilder=False):
        factor = 1 / w if wilder else 2 / (w + 1)
        out = []
        for j, seed in enumerate(rolling(a, w)):
            out.append(
                seed
                if seed is None or not out or out[-1] is None
                else out[-1] * (1 - factor) + factor * a[j]
            )
        return out

    def pair(a, b, fn):
        return [fn(x, y) if None not in (x, y) else None for x, y in zip(a, b, strict=True)]

    def diff(a):
        return [None] + [b - x for x, b in zip(a, a[1:], strict=False)]

    def quotient(a, b):
        return pair(a, b, lambda x, y: x / y if y else None)

    def fraction(x, y):
        return 100 * x / (x + y) if x + y else None

    z = dict(close=c, volume=v, time=[r["time"] for r in rows])
    for w in (20, 50, 100, 200):
        z[f"sma{w}"] = rolling(c, w)
    for w in (7, 9, 21, 50, 100, 200):
        z[f"ema{w}"] = exp(c, w)

    def sub(x, y):
        return x - y

    z["macd"] = pair(exp(c, 12), exp(c, 26), sub)
    z["signal"] = exp(z["macd"], 9)
    z["hist"] = pair(z["macd"], z["signal"], sub)
    gains, losses = ([None] + [max(0, s * x) for x in diff(c)[1:]] for s in (1, -1))
    z["rsi"] = pair(exp(gains, 14, True), exp(losses, 14, True), fraction)

    def raw(a, b, x, w):
        hi, lo = rolling(a, w, max), rolling(b, w, min)
        return pair(pair(x, lo, sub), pair(hi, lo, sub), lambda y, d: 100 * y / d if d else None)

    for key, r in (
        ("stoch", raw(h, lows, c, 14)),
        ("stochRsi", raw(z["rsi"], z["rsi"], z["rsi"], 14)),
    ):
        z[key + "K"] = rolling(r, 3)
        z[key + "D"] = rolling(z[key + "K"], 3)
    k = d = 50.0
    for key in "KDJ":
        z["kdj" + key] = []
    for r in raw(h, lows, c, 9):
        if r is not None:
            k = k * 2 / 3 + r / 3
            d = d * 2 / 3 + k / 3
        for key, val in zip("KDJ", (k, d, 3 * k - 2 * d), strict=True):
            z["kdj" + key].append(None if r is None else val)
    for key, a, w in (("roc", c, 12), ("volumeRoc", v, 1)):
        z[key] = [
            None if j < w or not a[j - w] else 100 * (a[j] - a[j - w]) / a[j - w] for j in range(n)
        ]
    tp = [sum(x) / 3 for x in zip(h, lows, c, strict=True)]

    def cci(x):
        avg = fmean(x)
        dev = fmean(abs(a - avg) for a in x)
        return (x[-1] - avg) / dev / 0.015 if dev else None

    z["cci"] = rolling(tp, 20, cci)
    tr = [max(h[j], c[j - 1]) - min(lows[j], c[j - 1]) if j else h[j] - lows[j] for j in range(n)]
    z["atr"] = exp(tr, 14, True)
    z["atrPct"] = pair(z["atr"], c, lambda a, b: 100 * a / b)
    dm = list(zip(diff(h)[1:], [-x for x in diff(lows)[1:]], strict=True))
    for idx, key in enumerate(("plusDI", "minusDI")):
        a = [None] + [100 * x[idx] if x[idx] > max(0, x[1 - idx]) else 0 for x in dm]
        z[key] = quotient(exp(a, 14, True), exp([None] + tr[1:], 14, True))
    dx = pair(z["plusDI"], z["minusDI"], lambda a, b: fraction(abs(a - b), 2 * min(a, b)))
    z["adx"] = exp(dx, 14, True)
    z["supertrend"] = []
    z["superDir"] = []
    u = b = s = None
    for j, w in enumerate(exp(tr, 10, True)):
        if w is not None:
            mid = (h[j] + lows[j]) / 2
            top, bot = mid + 3 * w, mid - 3 * w
            u = top if u is None or top < u or c[j - 1] > u else u
            b = bot if b is None or bot > b or c[j - 1] < b else b
            if s is None:
                s = 1 if c[j] >= mid else -1
            elif c[j] > u:
                s = 1
            elif c[j] < b:
                s = -1
        z["superDir"].append(s)
        z["supertrend"].append(b if s == 1 else u)
    z["bbMid"] = z["sma20"]
    dev = rolling(c, 20, pstdev)
    for sign, key in ((1, "bbHigh"), (-1, "bbLow")):
        z[key] = pair(z["bbMid"], dev, lambda m, x: m + sign * 2 * x)
    z["bbWidth"] = pair(dev, z["bbMid"], lambda a, b: 400 * a / b)
    z["percentB"] = quotient(pair(c, z["bbLow"], sub), pair(z["bbHigh"], z["bbLow"], sub))
    z["hv"] = rolling(
        diff(list(map(math.log, c))), 20, lambda x: 100 * pstdev(x) * math.sqrt(31536000000 / step)
    )
    for w in (20, 50):
        z[f"vol{w}"] = rolling(v, w)
    z["rvol"] = quotient(v, [None] + z["vol20"][:-1])
    z["obv"] = [0]
    for j in range(1, n):
        z["obv"].append(z["obv"][-1] + v[j] * ((c[j] > c[j - 1]) - (c[j] < c[j - 1])))
    cash = pair(tp, v, lambda x, y: x * y)
    exact = [sum(Fraction(str(row[key])) for key in ("high", "low", "close")) / 3 for row in rows]
    pos, neg = (
        rolling(
            [None] + [cash[j] if s * exact[j] > s * exact[j - 1] else 0 for j in range(1, n)],
            14,
            math.fsum,
        )
        for s in (1, -1)
    )
    z["mfi"] = pair(pos, neg, fraction)
    z["vwap"] = quotient(rolling(cash, 20, math.fsum), rolling(v, 20, math.fsum))
    return z


def compare(points, ref):
    errors = {}
    for key, expected in ref.items():
        error = []
        for j, (r, x) in enumerate(zip(points, expected, strict=True)):
            assert r.keys() == ref.keys()
            y = r[key]
            if x is None:
                assert y is None, (key, j, y)
            else:
                assert y is not None and math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-8), (
                    key,
                    j,
                    x,
                    y,
                )
                error.append(abs(x - y))
        errors[key] = [len(error), max(error, default=None)]
    return errors
