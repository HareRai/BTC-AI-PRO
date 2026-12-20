"""Report and canonical evidence. Wall-clock timing is outside result hashes."""

import csv
import hashlib
import io
import json
import platform

from ..analysis.config import DEFAULT as ANALYSIS
from ..analysis.config import VERSION as INDICATORS
from ..strategy.config import DEFAULT, RISK_VERSION
from ..strategy.config import VERSION as STRATEGY
from ..strategy.repository import dump
from .config import VERSION
from .metrics import benchmarks, groups, performance
from .validation import credibility, monte, research, summarize


def downsample(points, size=480):
    width = max(1, (len(points) + size - 1) // size)
    sampled = [points[0]]
    for start in range(1, len(points) - 1, width):
        chunk = points[start : start + width]
        for item in sorted(
            [
                min(chunk, key=lambda p: p["equity"]),
                max(chunk, key=lambda p: p["equity"]),
                max(chunk, key=lambda p: p["drawdown"]),
            ],
            key=lambda p: p["at"],
        ):
            if item["at"] > sampled[-1]["at"]:
                sampled.append(item)
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return sampled


def result(data, c, progress=lambda *a: None):
    quality = data.check(c.start, c.end)
    books = research(data, c, progress)
    r = books[0]
    progress("绩效计算中", len(r.curve) - 1, c.end, len(r.book.trades))
    m, daily, monthly = performance(r)
    grouped = groups(r)
    progress("稳健性分析中", len(r.curve) - 1, c.end, len(r.book.trades))
    validation = summarize(books)
    report = dict(
        version=VERSION,
        label="历史模拟 · 不代表未来收益",
        engine="minute-1",
        strategy=STRATEGY,
        risk=RISK_VERSION,
        indicators=INDICATORS,
        rules=DEFAULT.version,
        analysis=ANALYSIS.version,
        config=c.model_dump(mode="json"),
        snapshot=data.quality,
        quality=quality,
        metrics=m,
        groups=grouped,
        benchmarks=benchmarks(r, data),
        daily=daily,
        monthly=monthly,
        curve=downsample(r.curve),
        validation=validation,
        monte=monte(r.book.trades, c),
        credibility=credibility(
            m, validation, grouped["regime"], not quality["missing_settlements"]
        ),
        blocked=dict(r.blocked),
        counts=dict(r.count),
        costs={k: m[k] for k in ("gross", "fees", "funding", "slippage", "costs", "net")},
        execution="下一分钟起模拟，限价严格穿透，上一已收盘量限制，歧义先止损，窗口末平仓",
        fee_source="研究配置，非账户费率",
        funding_source="公开结算，缺失用显式情景" if c.funding == "historical" else "全情景",
        limits=[
            "事后下载版本，无法还原真实盘口与历史可见时间",
            "成交价代理标记价，不模拟强平",
            "历史样本不预测未来，重复调参会污染样本外",
            "递归指标从区间前预热启动，移窗种子与实时可能不同",
        ],
    )
    rows = dict(trades=r.book.trades, orders=r.history, equity=r.curve, events=r.book.events)
    report["rows"] = {key: len(v) for key, v in rows.items()}
    return report, rows


def canonical(report, rows):
    h = hashlib.sha256(dump(report).encode())
    for kind in sorted(rows):
        for row in rows[kind]:
            h.update((kind + dump(row) + "\n").encode())
    return h.hexdigest()


def readable(report):
    m = report["metrics"]
    body = [
        "# BTC AI Pro · 历史模拟",
        report["label"],
        "## 绩效",
        "| 指标 | 数值 |",
        "| --- | --- |",
    ]
    for k, v in m.items():
        if k != "unavailable":
            body.append(f"| {k} | {v if v is not None else m['unavailable'][k]} |")
    body += [
        "## 风险和假设",
        *report["limits"],
        "## 完整研究记录",
        "\x60\x60\x60json",
        json.dumps(report, ensure_ascii=False, indent=2, default=str),
        "\x60\x60\x60",
    ]
    return "\n".join(body)


def csv_rows(trades):
    out = io.StringIO()
    fields = "id name version side signal entered closed reference entry exit_average qty stop targets gross fees slippage funding net initial_risk r mfe mae reason invalid ambiguous regime".split()
    writer = csv.DictWriter(out, fields, extrasaction="ignore")
    writer.writeheader()
    for row in trades:
        writer.writerow(row)
    return out.getvalue()


def runtime():
    return dict(python=platform.python_version(), system=platform.system(), arch=platform.machine())
