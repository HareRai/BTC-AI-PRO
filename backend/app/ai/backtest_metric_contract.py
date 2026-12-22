"""Versioned presentation of existing, scope-bound backtest statistics."""

from decimal import Decimal, InvalidOperation

METRICS = {
    "windows": ("测试窗口", "个"),
    "trades": ("已平仓模拟交易", "笔"),
    "wins": ("盈利交易", "笔"),
    "losses": ("亏损交易", "笔"),
    "return_rate": ("收益率", "比例"),
    "drawdown": ("最大回撤", "比例"),
    "win_rate": ("胜率", "比例"),
    "net": ("净收益", "USDT"),
    "payoff": ("平均盈亏比", "倍"),
    "profit_factor": ("Profit Factor", "倍"),
    "avg_r": ("平均R倍数", "R"),
    "fees": ("手续费", "USDT"),
    "slippage": ("滑点", "USDT"),
    "funding": ("资金费", "USDT"),
    "missing_funding": ("缺失资金费结算", "次"),
}
COUNTS = {"windows", "trades", "wins", "losses", "missing_funding"}
NEEDS_TRADES = {"win_rate", "payoff", "profit_factor", "avg_r"}
NONNEGATIVE = COUNTS | {"drawdown", "win_rate", "payoff", "profit_factor", "fees", "slippage"}
PERIOD = tuple(key for key in METRICS if key != "windows")
ROLLING = ("windows", "trades", "wins", "return_rate", "win_rate")
FULL_ALIASES = {"return_rate": "total_return", "drawdown": "max_drawdown"}


def _decimal(value):
    # Decimal strings are how persisted ledger money arrives. Don't coerce bool,
    # parse unbounded text, round, or fill a missing value from another scope.
    if type(value) not in (Decimal, str, int, float):
        return None
    try:
        text = str(value)
        if len(text) > 48 or any(c not in "0123456789.eE+-" for c in text):
            return None
        n = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not n.is_finite() or (n and not -100 <= n.adjusted() <= 100):
        return None
    return n


def canonical(row, key):
    val = _decimal(row.get(key))
    if val is None or (key in NONNEGATIVE and val < 0) or (key == "win_rate" and val > 1):
        return None
    if key in COUNTS and val != val.to_integral_value():
        return None
    if key in NEEDS_TRADES:
        trades = _decimal(row.get("trades"))
        if trades is None or trades <= 0 or trades != trades.to_integral_value():
            return None
    if not val:
        return "0"
    # Remove superfluous trailing zeros without Decimal.normalize()'s context rounding.
    sign, digits, exponent = val.as_tuple()
    while digits[-1] == 0:
        digits, exponent = digits[:-1], exponent + 1
    canonical_value = Decimal((sign, digits, exponent))
    if -6 <= canonical_value.adjusted() <= 12:
        return format(canonical_value, "f")
    return str(canonical_value)


def capture(raw, validation, scopes):
    # Keep the mapping close to the producer while letting the soak verifier
    # construct its own reference from persisted fields rather than this projection.
    def project(row, keys):
        return {key: canonical(row, key) for key in keys}

    full = raw.get("metrics", {})
    result = {
        "full": project({key: full.get(FULL_ALIASES.get(key, key)) for key in PERIOD}, PERIOD)
    }
    table = validation.get("table")
    table = table if isinstance(table, dict) else {}
    for key, period in scopes.items():
        if period is None:
            continue
        row = table.get(key)
        if key == "holdout" and (
            not isinstance(row, dict)
            or (row.get("start"), row.get("end")) != (period["start"], period["end"])
        ):
            row = validation.get("holdout")
        row = row if isinstance(row, dict) else {}
        result[key] = project(row, PERIOD)
    windows = validation.get("walk")
    if isinstance(windows, list) and windows:
        result["rolling"] = project(
            {
                "windows": len(windows),
                "trades": validation.get("walk_trades"),
                "wins": validation.get("walk_wins"),
                "win_rate": validation.get("walk_win_rate"),
                "return_rate": validation.get("walk_mean"),
            },
            ROLLING,
        )
    return result


def scope_metrics(snapshot_backtest):
    return snapshot_backtest.get("numeric_metrics", {})


def detail(snapshot_backtest):
    lines = []
    metrics = scope_metrics(snapshot_backtest)
    for scope in ("full", "train", "validation", "holdout", "rolling"):
        if scope not in metrics:
            continue
        values = metrics[scope]
        keys = ROLLING if scope == "rolling" else PERIOD
        cells = []
        for key in keys:
            label, unit = METRICS[key]
            value = values[key]
            cells.append(f"{key} {label}（{unit}）={value if value is not None else '不可用'}")
        lines.append(f"指标明细[{scope}]；" + "；".join(cells))
    return lines
