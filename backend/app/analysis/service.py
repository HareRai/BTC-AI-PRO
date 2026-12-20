"""Bounded per-process analysis. No account, order or external model access."""

import json
import threading
from dataclasses import asdict
from hashlib import sha256
from statistics import mean, pstdev
from time import perf_counter

from ..data_version import digest
from ..market import STEPS, SYMBOL, Invalid
from .alignment import combine
from .config import DEFAULT, VERSION
from .history import capture, decode, validate
from .indicators import Series
from .regime import evaluate


def fingerprint(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


class Cache:
    def __init__(self):
        self.entries: dict = {}
        self.counts = {"hits": 0, "appends": 0, "rebuilds": 0, "errors": 0}

    def get(self, i, rows, p, anchors):
        key = (VERSION, p.version, i)
        old = self.entries.get(i)
        if old and old[0] == key and old[1] == rows and old[2] == anchors:
            self.counts["hits"] += 1
            return old[4], old[3]
        if (
            old
            and old[0] == key
            and len(rows) > len(old[1])
            and all(
                r[k] == rows[j][k]
                for j, r in enumerate(old[1])
                for k in ("time", "open", "high", "low", "close", "volume")
            )
        ):
            series = old[3]
            self.counts["appends"] += 1
            self.entries.pop(i)
        else:
            series = Series(i, p)
            self.counts["rebuilds"] += 1
        for row in rows[len(series.points) :]:
            series.append(row)
        result = evaluate(i, rows, series.points, p, anchors)
        result["input_hash"] = fingerprint([key, rows, anchors])
        result["input_range"] = [rows[0]["time"], rows[-1]["end"]]
        self.entries[i] = (key, rows, anchors, series, result)
        return result, series


def participation(c):
    result: dict = {"open_interest": None, "unavailable": {"open_interest": "持仓量单位未核实"}}
    for k in ("trades", "depth", "premiumIndex"):
        part = c.item(k)
        if part["state"] != "live" or part.get("reason"):
            result["unavailable"][k] = part["state"]
            continue
        data = part["data"]
        meta = dict(received=part["received"], source=part["source"], time=part["time"])
        if k == "trades":
            if not data or not all(type(x.get("isBuyerMaker")) is bool for x in data):
                result["unavailable"][k] = "缺少主动方向"
                continue
            buy = sum(float(x["qty"]) for x in data if not x["isBuyerMaker"])
            sell = sum(float(x["qty"]) for x in data if x["isBuyerMaker"])
            result[k] = dict(
                **meta, sample=len(data), buy_btc=buy, sell_btc=sell, delta_btc=buy - sell
            )
        elif k == "depth":
            bids, asks = [sum(float(x[1]) for x in data[side]) for side in ("bids", "asks")]
            result[k] = dict(
                **meta,
                bid_btc=bids,
                ask_btc=asks,
                imbalance=(bids - asks) / (bids + asks),
                note="短期挂单快照，不代表成交意图",
            )
        else:
            rate = float(data["lastFundingRate"])
            history = c.db.read(
                "SELECT body FROM funding WHERE t<? ORDER BY t DESC LIMIT 10",
                part["time"],
            )
            prior = [float(x["fundingRate"]) for x in history]
            std = pstdev(prior) if len(prior) >= 5 else None
            result[k] = dict(
                **meta,
                rate=rate,
                direction="正" if rate > 0 else "负" if rate < 0 else "零",
                change=rate - prior[0] if prior else None,
                z=(rate - mean(prior)) / std if std else None,
                comparison_count=len(prior),
            )
    return result


def blank(reason):
    return dict(
        analysis_validity=False,
        trend={"label": "无法判断"},
        market_regime="数据不足或异常",
        risk_warnings=[reason],
        analysis_reasons=[reason],
        unavailable_fields=["全部分析"],
        evidence_coverage=0,
        indicators={},
        support_zones=[],
        resistance_zones=[],
        divergences=[],
        market_structure={},
        trend_strength=None,
        volume_analysis={},
        volatility={},
        momentum=None,
    )


class Engine:
    def __init__(self, p=DEFAULT):
        self.p = p
        self.cache = Cache()
        self.lock = threading.Lock()
        self.elapsed = 0.0

    def metrics(self):
        counts = self.cache.counts.copy()
        calls = sum(counts[k] for k in ("hits", "appends", "rebuilds"))
        return dict(
            **counts, hit_rate=counts["hits"] / calls if calls else None, last_ms=self.elapsed
        )

    def run(self, c, interval=None, as_of=None, plot=False):
        with self.lock:
            start = perf_counter()
            p = self.p
            keys = list(STEPS) if interval is None else [interval]
            requested = list(dict.fromkeys([*keys, "1d", "1w"]))
            clock, cutoff, records = capture(c.db.engine, as_of, requested, p.window)
            live = as_of is None
            status = c.status() if live else {}
            base = dict(
                symbol=SYMBOL,
                exchange="BingX",
                analysis_time=cutoff,
                as_of=cutoff,
                algorithm_version=VERSION,
                config_version=p.version,
                data_source="BingX REST",
                mode="正式" if live else "历史观察",
                freshness=status["state"] if live else "历史",
                preview=False,
            )
            histories = {}
            errors = {}
            for i in requested:
                try:
                    rows = decode(records[i])
                    validate(i, rows, cutoff)
                    histories[i] = rows
                except (KeyError, ValueError, TypeError, ArithmeticError) as exc:
                    errors[i] = str(exc) if isinstance(exc, Invalid) else "输入异常"
            frames = {}
            for i in keys:
                rows = histories.get(i, [])
                source_error = errors.get(i)
                if live and not status["valid"]:
                    source_error = source_error or "行情未就绪 · " + status["state"]
                detail: dict = dict(
                    **base,
                    timeframe=i,
                    data_quality=source_error or "已确认连续",
                    latest_confirmed_candle_time=rows[-1]["end"] if rows else None,
                    available_at=max((r["available"] for r in rows), default=None),
                    timeframe_alignment={i: rows[-1]["end"] if rows else None},
                )
                if source_error:
                    detail.update(blank(source_error))
                else:
                    anchors = {
                        name: histories[k][-1]
                        for k, name in (("1d", "前日"), ("1w", "前周"))
                        if k in histories and STEPS[k] >= STEPS[i]
                    }
                    try:
                        calc, series = self.cache.get(i, rows, p, anchors)
                        if not calc["analysis_validity"]:
                            detail.update(blank("指标未预热"))
                        detail.update(calc)
                        if plot and calc["analysis_validity"]:
                            detail["data_version"] = digest(i, records)
                            detail["candles"] = [
                                {
                                    k: (r[k] if k == "time" else float(r[k]))
                                    for k in ("time", "open", "high", "low", "close", "volume")
                                }
                                for r in rows[-500:]
                            ]
                            detail["series"] = series.points[-500:]
                    except (ValueError, ArithmeticError, TypeError, KeyError):
                        self.cache.counts["errors"] += 1
                        self.cache.entries.pop(i, None)
                        detail.update(blank("计算异常"))
                frames[i] = detail
            self.elapsed = round((perf_counter() - start) * 1000, 3)
            if interval is not None:
                return frames[interval]
            combined = combine(frames, p)
            return dict(
                **base,
                **combined,
                frames=frames,
                timeframe="multi",
                timeframe_alignment={
                    i: x["latest_confirmed_candle_time"] for i, x in frames.items()
                },
                participation=participation(c)
                if live
                else {"unavailable": {"all": "历史快照未归档"}},
            )

    def config(self):
        return dict(
            algorithm_version=VERSION,
            config_version=self.p.version,
            parameters=asdict(self.p),
            weights=dict(zip(STEPS, self.p.weights, strict=True)),
        )
