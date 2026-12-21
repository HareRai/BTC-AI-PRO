"""One atomic SQLite hold before transport; integer micro-dollar accounting."""

import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_CEILING, InvalidOperation
from decimal import Decimal as D

M = 1_000_000


def integer(name, default, maximum):
    raw = os.getenv(name, str(default))
    if not re.fullmatch(r"[0-9]{1,9}", raw):
        return 0
    value = int(raw)
    return value if value <= maximum else 0


def dollars(name):
    raw = os.getenv(name, "0")
    if not re.fullmatch(r"[0-9]{1,7}(\.[0-9]{1,6})?", raw):
        return 0
    try:
        return int(D(raw) * M)
    except InvalidOperation:
        return 0


@dataclass(frozen=True)
class Policy:
    enabled: bool
    provider: str
    leased: bool
    model: str
    secret: str = field(repr=False)
    timeout: int
    max_input: int
    max_output: int
    daily_requests: int
    monthly_requests: int
    daily_budget: int
    monthly_budget: int
    in_price: int
    out_price: int

    @classmethod
    def load(cls):
        return cls(
            os.getenv("AI_ENABLED") == "1",
            os.getenv("AI_PROVIDER", "local"),
            os.getenv("AI_EXTERNAL_AUTHORIZED") == "1",
            os.getenv("OPENAI_MODEL", ""),
            os.getenv("OPENAI_API_KEY", ""),
            integer("AI_TIMEOUT_SECONDS", 6, 15),
            integer("AI_MAX_INPUT_TOKENS", 4096, 16384),
            integer("AI_MAX_OUTPUT_TOKENS", 384, 4096),
            integer("AI_DAILY_REQUEST_LIMIT", 0, 1000),
            integer("AI_MONTHLY_REQUEST_LIMIT", 0, 30000),
            dollars("AI_DAILY_BUDGET"),
            dollars("AI_MONTHLY_BUDGET"),
            dollars("AI_INPUT_USD_PER_MILLION"),
            dollars("AI_OUTPUT_USD_PER_MILLION"),
        )

    def reason(self):
        if not self.enabled or self.provider != "openai":
            return "disabled"
        if not self.leased:
            return "not_authorized"
        if not self.secret or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", self.model):
            return "unconfigured"
        if (
            not self.daily_requests
            or not self.monthly_requests
            or not self.daily_budget
            or not self.monthly_budget
            or not self.in_price
            or not self.out_price
        ):
            return "budget_exhausted"
        if not self.timeout or not self.max_input or self.max_output < 64:
            return "invalid_config"
        return None

    def price(self, in_tokens, out_tokens):
        raw = D(in_tokens * self.in_price + out_tokens * self.out_price) / M
        return int(raw.to_integral_value(rounding=ROUND_CEILING))

    def worst(self):
        return self.price(self.max_input, self.max_output)


def periods(at):
    clock = datetime.fromtimestamp(at / 1000, UTC)
    start = clock.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000), int(start.replace(day=1).timestamp() * 1000)


def meter(sql, at, provider):
    day, month = periods(at)
    row = (
        sql(
            """SELECT
      count(*) FILTER(WHERE at>=?) AS daily,
      count(*) AS monthly,
      coalesce(sum(CASE WHEN state='running' THEN reserve ELSE charged END) FILTER(WHERE at>=?),0) AS day_cost,
      coalesce(sum(CASE WHEN state='running' THEN reserve ELSE charged END),0) AS month_cost,
      coalesce(sum(unknown),0) AS unknown, coalesce(sum(input_tokens),0) AS input_tokens,
      coalesce(sum(output_tokens),0) AS output_tokens,
      count(*) FILTER(WHERE state='complete' AND reason IS NULL) AS success,
      count(*) FILTER(WHERE state='failed' OR reason IS NOT NULL) AS failures,
      count(*) FILTER(WHERE sent=1) AS sent,
      coalesce(sum(duration_ms),0) AS duration_ms
      FROM ai_job WHERE provider=? AND at>=?""",
            (day, day, provider, month),
        )
        .mappings()
        .one()
    )
    return dict(row)


def denial(sql, policy, at, provider="openai", mock_limit=500):
    m = meter(sql, at, provider)
    if provider == "mock":
        return "budget_exhausted" if m["daily"] >= mock_limit else None
    reason = policy.reason()
    if reason:
        return reason
    if m["daily"] >= policy.daily_requests or m["monthly"] >= policy.monthly_requests:
        return "request_limit"
    cost = policy.worst()
    if m["day_cost"] + cost > policy.daily_budget or m["month_cost"] + cost > policy.monthly_budget:
        return "budget_exhausted"
    return None
