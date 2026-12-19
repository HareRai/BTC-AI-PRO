from decimal import Decimal

import pytest

from app.candle_archive import gaps, normalize, reconcile
from app.market import STEPS, Invalid

T = 1800000000000


def row(t=T, close="101"):
    return dict(time=t, open="100", high="110", low="90", close=close, volume="2")


@pytest.mark.parametrize("interval", list(STEPS))
def test_boundaries(interval):
    step = STEPS[interval]
    offset = 4 * 86400000 if interval == "1w" else 0
    t = T - (T - offset) % step
    assert not normalize(row(t), interval, t + step - 1).closed
    assert normalize(row(t), interval, t + step).closed


def test_open_update():
    a = normalize(row(), "1m", T + 1)
    b = normalize(row(close="102"), "1m", T + 2)
    assert reconcile(a, b).close == Decimal("102")
    assert reconcile(b, a) == b


def test_closed_conflict():
    a = normalize(row(), "1m", T + 60000)
    b = normalize(row(close="102"), "1m", T + 60001)
    with pytest.raises(Invalid, match="conflict"):
        reconcile(a, b)


def test_decimal_equivalence():
    a = normalize(row(close="101.0"), "1m", T + 60000)
    b = normalize(row(close="101.00"), "1m", T + 60001)
    assert reconcile(a, b) == a


def test_missing_range():
    a = normalize(row(), "1m", T + 240000)
    b = normalize(row(T + 180000), "1m", T + 240000)
    assert gaps([b, a, a], "1m") == [(T + 60000, T + 120000)]


@pytest.mark.parametrize("patch", [{"close": "NaN"}, {"low": "120"}, {"symbol": "ETH-USDT"}])
def test_invalid(patch):
    with pytest.raises(Invalid):
        normalize(row() | patch, "1m", T + 60000)
