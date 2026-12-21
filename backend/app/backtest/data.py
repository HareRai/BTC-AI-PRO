"""Pinned BingX download, kept separate from point-in-time analysis_versions."""

import gzip
import hashlib
import json
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

from ..archive import boundary
from ..candle_archive import normalize
from ..market import STEPS, SYMBOL, Invalid
from .download import DAY, FIELDS

MINUTE = 60000
SETTLE = 8 * 3600000


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def aggregate(group):
    return (
        group[0][0],
        max(x[1] for x in group),
        min(x[2] for x in group),
        group[-1][3],
        sum(x[4] for x in group),
    )


class Snapshot:
    def __init__(self, path, expected, progress=lambda *a: None):
        if not expected or digest(path) != expected:
            raise Invalid("snapshot hash")
        self.version = expected
        self.rows: dict = {k: {} for k in STEPS}
        self.rates: dict = {}
        self.failed = []
        duplicates: Counter = Counter()
        counts: Counter = Counter()
        seen = 0
        with gzip.open(path, "rt") as fp:
            header = json.loads(next(fp))
            self.header = header
            if (header["symbol"], header["exchange"], header["market"]) != (
                SYMBOL,
                "BingX",
                "swap",
            ):
                raise Invalid("source")
            footer: dict = {}
            for line in fp:
                page = json.loads(line)
                if footer:
                    raise Invalid("trailing page")
                if page.get("complete"):
                    footer = page
                    continue
                if "unavailable" in page:
                    self.failed.append(page)
                    continue
                k = page["k"]
                dst = self.rates if k == "funding" else self.rows[k]
                prev = None
                duplicates[k] += page["duplicates"]
                if (
                    not page["end"] <= page["requested"] <= page["received"]
                    or page["requested"] < header["downloaded"]
                ):
                    raise Invalid("page time")
                for t, *fields in page["rows"]:
                    seen += 1
                    if (
                        seen > 1300000
                        or type(t) is not int
                        or not page["left"] <= t < page["end"]
                        or (prev is not None and t <= prev)
                    ):
                        raise Invalid("page order or bounds")
                    prev = t
                    value: object
                    if k == "funding":
                        rate = D(fields[0])
                        if not rate.is_finite() or abs(rate) > 1 or t % MINUTE:
                            raise Invalid("settlement")
                        value = rate
                    else:
                        r = normalize(
                            dict(time=t, **dict(zip(FIELDS, fields, strict=True))),
                            k,
                            page["requested"],
                        )
                        if not r.closed or t + STEPS[k] > page["end"] or r.high > 2 * r.low:
                            raise Invalid("unclosed or abnormal")
                        value = (r.open, r.high, r.low, r.close, r.volume)
                    if t in dst:
                        if dst[t] != value:
                            raise Invalid("conflicting revision")
                        duplicates[k] += 1
                    dst[t] = value
                    counts[k] += 1
                if seen // 20000 != (seen - len(page["rows"])) // 20000:
                    progress("数据准备中", seen)
            if not footer or footer["finished"] < header["downloaded"] or digest(path) != expected:
                raise Invalid("incomplete or changed")
        self.end = header["end"]
        self.quality: dict = dict(
            header=header,
            finished=footer["finished"],
            version=expected,
            duplicates=dict(duplicates),
            unavailable=self.failed,
            native=dict(counts),
            periods={},
            cross={},
            revisions="冻结下载版本，此前修订未知",
            abnormal=0,
        )
        minutes = self.rows["1m"]
        if not minutes:
            raise Invalid("no minutes")
        # Only complete buckets. Compare all overlapping native candles before use.
        for k, step in STEPS.items():
            values = self.rows[k]
            if k != "1m":
                n = matched = volume_diff = conflicts = 0
                for t in range(boundary(k, min(minutes) - 1) + step, boundary(k, self.end), step):
                    try:
                        group = [minutes[j] for j in range(t, t + step, MINUTE)]
                    except KeyError:
                        continue
                    bar = aggregate(group)
                    if t in values:
                        matched += 1
                        if values[t][:4] != bar[:4]:
                            conflicts += 1
                        if values[t][4] != bar[4]:
                            volume_diff += 1
                    else:
                        n += 1
                    values[t] = bar
                self.quality["cross"][k] = dict(
                    overlap=matched, ohlc_diff=conflicts, volume_diff=volume_diff, derived_extra=n
                )
                if not matched or conflicts:
                    raise Invalid(f"{k} aggregation: {matched} checks, {conflicts} conflicts")
            begin = min(values)
            finish = max(values) + step
            total = (boundary(k, self.end) - begin) // step
            self.quality["periods"][k] = dict(
                first=begin,
                end=finish,
                count=len(values),
                missing=total - len(values),
                ratio=len(values) / total,
            )
        self.quality["funding"] = dict(
            first=min(self.rates, default=None),
            last=max(self.rates, default=None),
            count=len(self.rates),
        )
        self.quality["targets"] = {
            str(d): self.check(self.end - d * DAY, self.end, False) for d in (30, 90, 180, 365, 730)
        }

    def check(self, start, end, strict=True):
        gaps = {}
        for k, step in STEPS.items():
            data = self.rows[k]
            left = boundary(k, start) - 200 * step
            required = range(left, boundary(k, end), step)
            gaps[k] = sum(t not in data for t in required)
        if strict and (start >= end or end > self.end or any(gaps.values())):
            raise Invalid("缺少已收盘行情或预热 " + str(gaps))
        absent = sum(
            t not in self.rates for t in range((start // SETTLE + 1) * SETTLE, end + 1, SETTLE)
        )
        return dict(missing=gaps, usable=not any(gaps.values()), missing_settlements=absent)

    def bar(self, k, t):
        return dict(
            time=t,
            end=t + STEPS[k],
            available=t + STEPS[k],
            **dict(zip(FIELDS, map(str, self.rows[k][t]), strict=True)),
        )
