"""Synthetic PR #8 reproduction. Run unchanged against either implementation."""

import json

from test_backtest import START, D, Replay, bar, cfg, order


def reproduce():
    for d in (1, -1):
        for model, candle in [
            ("market", bar(50000, 50000, 50000, 50000, 0)),
            (
                "limit",
                bar(50060, 50300, 50049, 50050) if d == 1 else bar(49940, 49951, 49700, 49950),
            ),
        ]:
            r = Replay(cfg())
            o = dict(order(d), kind=model, ready=START)
            r.orders.append(o)
            r.history.append(o)
            r.last_volume = D(100)
            r.minute(START, candle, {})
            yield dict(
                synthetic=True,
                side=d,
                model=model,
                bar=candle,
                prior_volume=100,
                anchor=o["ticket"]["anchor"],
                limit=o["ticket"]["plan"]["entry"],
                deviation=o["ticket"]["plan"]["deviation"],
                positions=[x["qty"] for x in r.book.positions],
                state=o["state"],
                fills=r.book.fills,
                events=r.book.events,
            )


if __name__ == "__main__":
    print(json.dumps(list(reproduce()), default=str, ensure_ascii=False, indent=2))
