"""Synthetic self-test, never a source of live market data or plans."""
import json
import math
from types import SimpleNamespace

import app.analysis.service as svc
from app.archive import boundary
from app.market import STEPS
from app.strategy.config import DEFAULT
from app.strategy.signals import check_frames

AT = 1796083237000


def run(stale=False):
    records = {}
    for period, step in STEPS.items():
        end = boundary(period, AT)
        rows = []
        for j in range(240):
            t = end - (240 - j) * step
            x = round(100 + 9 * math.sin(j / 5) + 4 * math.sin(j / 17) + j / 50, 4)
            values = dict(
                symbol="BTC-USDT", interval=period, source="BingX REST",
                time=t, end=t+step, requested=t+step, updated=t+step, closed=True,
                open=str(x), close=str(x), high=str(x+1), low=str(x-1), volume=str(100+j%17*10),
            )
            rows.append(("confirmed", json.dumps(values), t+step))
        records[period] = rows
    if stale:
        records["1m"].pop()
    cap = svc.capture
    try:
        svc.capture = lambda *_: (AT, AT, records)
        a = svc.Engine().run(SimpleNamespace(db=SimpleNamespace(engine=None)), as_of=AT, plot=True)
    finally:
        svc.capture = cap
    frames = {k: bool(f["analysis_validity"]) for k, f in a["frames"].items()}
    gate = check_frames(a, AT, DEFAULT, "历史观察", "历史", svc.DEFAULT.version)
    assert set(frames) == set(STEPS)
    assert sum(frames.values()) == (7 if stale else 8)
    if stale:
        assert not frames["1m"] and gate
    return {"frames": frames, "gate": gate}
