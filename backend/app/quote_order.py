"""Exchange trade ordering only; no inference from receipt or another source."""

from decimal import Decimal

from .market import number


class TradeOrder:
    """Monotonic exchange-time witness, maintained across socket generations.

    A same-timestamp disagreement invalidates the entire newest time group.
    No additional equal-time trade or later REST response can settle it. A
    strictly later WS trade may restore *quote* evidence; all other collector
    and strategy gates still apply independently.
    """

    def __init__(self) -> None:
        self.time = 0
        self.price: Decimal | None = None
        self.ambiguous = False

    def observe(self, stamp: int, price: object) -> bool:
        value = number(price)
        if stamp < self.time:
            return False
        if stamp == self.time:
            if value != self.price:
                self.ambiguous = True
            return False
        self.time, self.price = stamp, value
        self.ambiguous = False
        return True
