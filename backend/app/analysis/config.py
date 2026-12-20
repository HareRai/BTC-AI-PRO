"""Versioned engineering defaults. No trading thresholds."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256

from ..market import STEPS

VERSION = "0.3.0"
RULESET = "2026-12-20.1"
GROUPS = {"宏观": ("1w", "1d"), "主要": ("4h", "1h"), "局部": ("30m", "15m"), "短期": ("5m", "1m")}


@dataclass(frozen=True)
class Config:
    sma: tuple[int, ...] = (20, 50, 100, 200)
    ema: tuple[int, ...] = (7, 9, 21, 50, 100, 200)
    macd: tuple[int, int, int] = (12, 26, 9)
    adx: int = 14
    super_period: int = 10
    multiplier: float = 3.0
    rsi: int = 14
    stoch: tuple[int, int, int] = (14, 3, 3)
    stoch_rsi: tuple[int, int, int] = (14, 3, 3)
    cci: int = 20
    roc: int = 12
    atr: int = 14
    bb: int = 20
    deviations: float = 2.0
    hv: int = 20
    volumes: tuple[int, ...] = (20, 50)
    mfi: int = 14
    vwap: int = 20
    volume_roc: int = 1
    wing: int = 3
    swing_atr: float = 0.5
    break_atr: float = 0.2
    radius: float = 0.35
    min_gap: int = 5
    max_gap: int = 60
    rank_window: int = 60
    weights: tuple[int, ...] = (2, 5, 8, 10, 15, 25, 20, 15)
    required: tuple[str, ...] = ("1d", "4h", "1h")
    minimum: int = 75
    window: int = 640

    def __post_init__(self):
        if (
            len(self.weights) != len(STEPS)
            or sum(self.weights) != 100
            or min(self.weights) < 0
            or not set(self.required) <= STEPS.keys()
        ):
            raise ValueError("weights")
        if (
            not 1 <= self.minimum <= 100
            or self.window < 200
            or self.window > 1000
            or self.min_gap > self.max_gap
            or self.macd[0] >= self.macd[1]
        ):
            raise ValueError("bounds")
        if not {9, 21, 50} <= set(self.ema) or len(self.volumes) != 2:
            raise ValueError("trend periods")
        for k, v in asdict(self).items():
            if k not in ("weights", "required") and any(
                not 0 < x <= 1000 for x in (v if isinstance(v, tuple) else [v])
            ):
                raise ValueError(k)

    @property
    def version(self):
        return sha256(json.dumps([RULESET, asdict(self)], sort_keys=True).encode()).hexdigest()[:16]


DEFAULT = Config()
