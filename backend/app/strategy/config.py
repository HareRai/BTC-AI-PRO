"""All percentages in the private profile use percent points, not fractions."""

from dataclasses import asdict, dataclass
from decimal import Decimal as D
from math import isfinite
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..analysis.service import fingerprint
from ..market import SYMBOL

VERSION = "0.4.0"
RISK_VERSION = "linear-1"
NAMES = ("趋势跟随", "趋势回调", "结构突破", "震荡区间", "假突破反转", "多周期共振")
MODES = ("市价参考", "限价区间", "突破确认", "限价区间", "回踩确认", "市价参考")
WEIGHTS = (20, 15, 20, 15, 10, 10, 10)
GATES = ("多周期方向", "环境适配", "结构区域", "入场确认", "量能动量", "净盈亏比", "波动风险")


@dataclass(frozen=True)
class Rules:
    adx: int = 25
    flat: int = 20
    strength: int = 45
    rvol: float = 1.0
    burst: float = 1.5
    stretch: float = 2.0
    retrace: float = 0.75
    breakout: float = 0.2
    buffer: float = 0.4
    band: float = 0.1
    deviation: float = 0.5
    min_stop: float = 0.5
    max_stop: float = 4.0
    extreme: float = 0.98
    rsi: int = 40
    consensus: float = 0.65
    recent: int = 8
    freshness: int = 10000
    ttl: tuple[int, ...] = (15, 15, 10, 10, 10, 15)
    multiples: tuple[float, ...] = (1.5, 2.25, 3.0)
    weights: tuple[int, ...] = WEIGHTS
    conflict: str = "观望"
    revision: str = "2026-12-20.3"
    lifecycle: tuple[str, ...] = (
        "trend-1",
        "pullback-1",
        "breakout-1",
        "range-1",
        "reversal-1",
        "consensus-1",
    )

    def __post_init__(self):
        if (
            len(self.lifecycle) != len(NAMES)
            or not all(self.lifecycle)
            or len(self.weights) != 7
            or sum(self.weights) != 100
            or min(self.weights) < 0
            or len(self.ttl) != 6
            or min(self.ttl) <= 0
            or self.conflict != "观望"
            or not (
                0 < self.min_stop < self.max_stop
                and 0 < self.band < self.deviation
                and 0 < self.extreme <= 1
                and 0 < self.consensus <= 1
            )
            or len(self.multiples) != 3
            or not 0 < self.multiples[0] < self.multiples[1] < self.multiples[2]
            or not 2 <= self.recent <= 500
            or not 0 < self.freshness <= 10000
            or not 0 < self.rsi < 50
            or not 0 < self.flat < self.adx <= 100
            or any(
                not isfinite(x) or x <= 0
                for x in (
                    self.strength,
                    self.rvol,
                    self.burst,
                    self.stretch,
                    self.retrace,
                    self.breakout,
                    self.buffer,
                    *self.multiples,
                )
            )
        ):
            raise ValueError("配置无效")

    @property
    def version(self):
        return fingerprint([VERSION, RISK_VERSION, asdict(self)])[:20]


DEFAULT = Rules()
Positive = Annotated[D, Field(gt=0, le=10**9, max_digits=18, decimal_places=8, allow_inf_nan=False)]


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    capital: Positive
    risk: Annotated[Positive, Field(le=100)]
    cap: Positive
    min_rr: Annotated[Positive, Field(le=100)]
    notional: Positive
    leverage: Annotated[Positive, Field(ge=1, le=100)]
    fee: Annotated[Positive, Field(le=5)]
    slip: Annotated[Positive, Field(le=5)]
    funding: Annotated[Positive, Field(le=10)]
    max_rank: Annotated[Positive, Field(le=100)]
    max_active: int = Field(ge=1, le=6, strict=True)
    minutes: int = Field(ge=1, le=60, strict=True)
    shares: tuple[int, int, int]
    enabled: tuple[str, ...]

    @model_validator(mode="after")
    def check(self):
        if (
            sum(self.shares) != 100
            or min(self.shares) <= 0
            or not self.enabled
            or len(set(self.enabled)) != len(self.enabled)
            or not set(self.enabled) <= set(NAMES)
        ):
            raise ValueError("比例或策略选择无效")
        return self

    @property
    def budget(self):
        return min(self.cap, self.capital * self.risk / 100)


# Pinned cross-check with public BTC-USDT perpetual rules. A change requires review.
TICK = D("0.1")
STEP = D("0.0001")
MIN_VALUE = D(2)


def specification(at):
    return dict(
        asset="BTC",
        currency="USDT",
        quantityPrecision=4,
        pricePrecision=1,
        status=1,
        checked=at,
        symbol=SYMBOL,
        step=str(STEP),
        tick=str(TICK),
        min_qty=str(STEP),
        min_value=str(MIN_VALUE),
        source="BingX v2/quote/contracts",
    )


def contract(rows, at):
    matches = [r for r in rows if r["symbol"] == SYMBOL]
    expected = dict(asset="BTC", currency="USDT", quantityPrecision=4, pricePrecision=1, status=1)
    if len(matches) != 1 or any(matches[0].get(k) != v for k, v in expected.items()):
        raise ValueError("合约规则未核实")
    x = matches[0]
    if (
        D(str(x["size"])) != STEP
        or D(str(x["tradeMinQuantity"])) != STEP
        or D(str(x["tradeMinUSDT"])) != MIN_VALUE
        or x.get("maintainTime") != 0
        or x.get("offTime") != 0
    ):
        raise ValueError("合约规则变更")
    return specification(at)
