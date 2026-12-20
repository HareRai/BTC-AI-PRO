import platform
import resource
import sys
import time
from pathlib import Path

from check_phase5 import profile

from app.backtest.config import Study
from app.backtest.data import DAY, Snapshot, digest
from app.backtest.report import canonical, result
from app.backtest.validation import design
from app.strategy.config import Profile
from app.strategy.repository import dump

path, days, cadence, commit, dest = sys.argv[1:6]
days = int(days)
start = time.time()
s = Snapshot(path, digest(path))
print(s.version, s.check(s.end - days * DAY, s.end, False), flush=True)
c = Study(
    start=s.end - days * DAY,
    end=s.end,
    profile=Profile(**profile()),
    cadence=cadence,
    train=14 if days < 90 else 45,
    test=7 if days < 90 else 15,
    stride=7 if days < 90 else 15,
)
print(len(design(c)), flush=True)


def update(state, n, t=0, trades=0):
    if n % 14400 == 0 or state != "回测执行中":
        print(state, n, t, trades, time.time() - start, flush=True)


report, rows = result(s, c, update)
report["commit"] = commit
checksum = canonical(report, rows)
out = Path(dest)
out.mkdir(exist_ok=True)
prefix = str(days) + "d-" + cadence
(out / (prefix + ".json")).write_text(dump(report) + "\n")
summary = {
    k: v
    for k, v in report.items()
    if k not in ("curve", "daily", "monthly", "validation", "groups", "snapshot")
}
val = report["validation"]
summary["validation"] = {k: v for k, v in val.items() if k not in ("table", "stress")}
summary["cohorts"] = {
    k: {
        f: v[f]
        for f in (
            "start",
            "end",
            "trades",
            "signals",
            "net",
            "drawdown",
            "return_rate",
            "risk_events",
            "missing_funding",
            "ambiguous",
            "avg_r",
            "profit_factor",
            "sharpe",
        )
    }
    for k, v in val["table"].items()
}
summary["groups"] = report["groups"]
summary["stress"] = {k: v["delta"] for k, v in val["stress"].items()}
summary["trades"] = rows["trades"]
summary.update(
    wall_start=start,
    wall_end=time.time(),
    elapsed=time.time() - start,
    peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    dataset=s.version,
    checksum=checksum,
    python=platform.python_version(),
    os=platform.system(),
    report_sha256=digest(out / (prefix + ".json")),
)
(out / (prefix + "-summary.json")).write_text(dump(summary) + "\n")
print(prefix, summary["elapsed"], summary["peak_kib"], report["metrics"], flush=True)
