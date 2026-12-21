from decimal import Decimal as D
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..market import STEPS
from ..strategy.config import Positive, Profile
from .download import DAY

VERSION = "0.5.0"


class Study(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    start: int = Field(strict=True, ge=1500000000000)
    end: int = Field(strict=True, le=4102444800000)
    profile: Profile
    cadence: str = "5m"
    maker: Positive = D("0.02")
    slip_model: Literal["percent", "bps", "fixed", "volatility"] = "percent"
    slip_size: Positive | None = None
    participation: Positive = D("1")
    order: Literal["auto", "market", "limit", "trigger"] = "auto"
    delay: int = Field(default=0, ge=0, le=60)
    funding: Literal["historical", "scenario"] = "historical"
    scenario_rate: D = Field(default=D("0.01"), ge=-1, le=1)
    margin: Literal["cross", "isolated"] = "cross"
    utilization: Positive = D("80")
    drawdown: Positive = D("20")
    daily: Positive = D("5")
    streak: int = Field(default=4, ge=1, le=100)
    cooldown: int = Field(default=1440, ge=1, le=10080)
    seed: int = Field(default=42, ge=0, le=2**31)
    simulations: int = Field(default=100, ge=1, le=1000)
    split: tuple[int, int] | None = None
    train: int = Field(default=14, ge=1, le=730)
    test: int = Field(default=7, ge=1, le=365)
    stride: int = Field(default=7, ge=1, le=365)
    expanding: bool = False
    research: bool = True
    parameter: Literal[
        "rvol", "buffer", "targets", "risk", "min_rr", "minutes", "max_rank", "score", "rsi"
    ] = "risk"
    grid: tuple[float, float, float] = (0.5, 1.5, 0.5)

    @model_validator(mode="after")
    def bounds(self):
        if (
            self.cadence not in STEPS
            or self.start % 60000
            or self.end % 60000
            or not 0 < self.end - self.start <= 730 * DAY
        ):
            raise ValueError("UTC range")
        if self.split and (
            not self.start < self.split[0] < self.split[1] < self.end
            or any(x % 60000 for x in self.split)
        ):
            raise ValueError("split")
        if (
            self.stride < self.test
            or self.profile.leverage > 5
            or self.maker > 5
            or max(self.participation, self.utilization, self.drawdown, self.daily) > 100
            or self.slip_size
            and self.slip_size > 1000
        ):
            raise ValueError("risk limits or overlapping tests")
        lo, hi, step = self.grid
        if (
            not 0 < lo <= hi <= 100
            or step <= 0
            or (hi - lo) / step > 7
            or self.parameter in ("minutes", "rsi")
            and (lo < 2 or hi > 60 or any(int(x) != x for x in self.grid))
        ):
            raise ValueError("search bounds")
        return self
