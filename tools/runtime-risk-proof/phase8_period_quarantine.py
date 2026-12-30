"""Isolated forming-volume diagnostics. Never a source of strategy candles.

The existing collector's global fence and admission remain unchanged. This
ledger preserves each incident until *after* both its close and the original
five-minute quiet period and a fresh exact closed pair. Only coordinates (not
forming OHLCV) may be matched against the independent closed authority.
"""
from collections import Counter
from decimal import Decimal

from app.market import Invalid, STEPS, SYMBOL

QUIET = 300000


class PeriodQuarantine:
    def __init__(self):
        self.last = {}  # diagnostic raw predecessor, never a candle authority
        self.fences = {}
        self.rollbacks = Counter()
        self.frames = Counter()
        self.recovered = []
        self.max_receipt = 0

    def on_row(self, period, row, receipt, elapsed):
        from app.archive import candle

        if period not in STEPS or type(receipt) is not int or type(elapsed) is not int:
            raise Invalid('shadow coordinate')
        if not isinstance(row, dict):
            raise Invalid('shadow shape')
        value = candle(period, dict(time=row['T'], open=row['o'], high=row['h'],
                                  low=row['l'], close=row['c'], volume=row['v']),
                       receipt, 'BingX WS')
        self.frames[period] += 1
        if value['closed']:
            # Even a closed-looking WS snapshot is not an authoritative close.
            return None
        opening, volume = value['time'], Decimal(value['volume'])
        prior = self.last.get(period)
        if prior and opening < prior[0]:
            raise Invalid('shadow forming coordinate regression')
        self.last[period] = (opening, volume, receipt, elapsed)
        if prior is None or opening != prior[0] or volume >= prior[1]:
            return None
        key = (period, opening)
        if key not in self.fences and len(self.fences) >= 16:
            raise Invalid('shadow quarantine bound')
        self.rollbacks[period] += 1
        self.max_receipt = max(self.max_receipt, receipt)
        self.fences[key] = (receipt, elapsed)
        repair_after = max(opening + STEPS[period], receipt + QUIET)
        return dict(period=period, opening=opening, prior_volume=str(prior[1]),
                    current_volume=str(volume), prior_receipt=prior[2],
                    receipt=receipt, elapsed=elapsed, repair_after=repair_after)

    def confirmed(self, period, pair, rows, cutoff, elapsed):
        """Caller has already used the original independent pair validator.

        Recheck the exact coordinate and clocks; no use of a value from WS.
        A pair acquired before quiet expiration may prove history but cannot
        clear the original incident. No requests are triggered by this method.
        """
        import json

        confirmed = {json.loads(r[1])['time']: json.loads(r[1]) for r in rows}
        released = []
        for (name, opening), (receipt, re) in list(self.fences.items()):
            if name != period:
                continue
            bar = confirmed.get(opening)
            if (bar is None or bar.get('closed') is not True
                    or bar.get('end') != opening + STEPS[name]):
                continue
            deadline = max(opening + STEPS[name], receipt + QUIET)
            if (cutoff < deadline or elapsed < re + QUIET
                    or any(p['requested'] < deadline or p['requestedElapsed'] < re + QUIET
                           for p in pair)):
                continue
            coordinate = dict(period=name, opening=opening, receipt=receipt,
                              repair_after=deadline, confirmed_at=cutoff)
            self.fences.pop((name, opening))
            self.recovered.append(coordinate)
            released.append(coordinate)
        return released

    def snapshot(self):
        return dict(rollbacks=dict(self.rollbacks), frames=dict(self.frames),
                    unresolved=[dict(period=p, opening=o, receipt=w, elapsed=e,
                                     repair_after=max(o+STEPS[p], w+QUIET))
                                for (p,o),(w,e) in sorted(self.fences.items())],
                    recovered=len(self.recovered), original_live_ready=False, publish=False)
