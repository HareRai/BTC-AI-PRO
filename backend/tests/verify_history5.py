"""Audit the published research artifacts without rerunning long experiments."""

import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path


def check(condition, field):
    if not condition:
        raise ValueError(field)


def verify(folder, name):
    root = Path(folder)
    raw = (root / (name + ".json")).read_bytes()
    result = json.loads(raw)
    evidence = json.loads((root / (name + "-summary.json")).read_bytes())
    quality = json.loads((root / "quality.json").read_bytes())
    check(hashlib.sha256(raw).hexdigest() == evidence["report_sha256"], "report digest")
    c = result["config"]
    m = result["metrics"]
    v = result["validation"]
    table = v["table"]
    check(result["snapshot"] == quality["verified"], "quality provenance")
    check(result["snapshot"]["version"] == evidence["dataset"], "dataset")
    check(result["snapshot"]["header"]["parent"] == quality["original"], "archive")
    check(not any(result["quality"]["missing"].values()) and not m["missing_funding"], "gaps")
    check(
        len(c["profile"]["enabled"]) == 6 and len(set(c["profile"]["enabled"])) == 6, "strategies"
    )
    check(c == evidence["config"] and m == evidence["metrics"], "summary")
    check(result["commit"] == evidence["commit"] and len(result["commit"]) == 40, "revision")
    check(
        len(evidence["checksum"]) == 64
        and result["rows"]["equity"] == (c["end"] - c["start"]) // 60000 + 1,
        "full equity",
    )
    check(result["curve"][0]["at"] == c["start"] and result["curve"][-1]["at"] == c["end"], "clock")
    check(D(result["curve"][-1]["equity"]) == D(m["equity"]), "terminal NAV")
    for k in c["profile"]["enabled"]:
        check(table["single/" + k]["profile"]["enabled"] == [k], "independent accounts")
    check(len(v["stress"]) == 7 and len(v["correlation"]) == 15, "research variants")
    check(
        table["train"]["end"] == table["validation"]["start"]
        and table["validation"]["end"] == table["holdout"]["start"],
        "chronological holdout",
    )
    right = c["start"]
    for j, window in enumerate(v["walk"]):
        train = table[f"walk/{j}/train"]
        test = table[f"walk/{j}/test"]
        check(train["end"] == window["frozen"] == test["start"] >= right, "overlapping tests")
        right = test["end"]
        check(right <= c["end"], "window outside range")
    trades = evidence["trades"]
    check(m["trades"] == len(trades) == result["rows"]["trades"], "trade count")
    for t in trades:
        check(t["signal"] <= t["entered"] <= t["closed"] <= c["end"], "execution chronology")
        change = D(t["gross"]) - D(t["fees"]) - D(t["slippage"]) - D(t["funding"])
        check(abs(change - D(t["net"])) <= D("1e-12"), "trade ledger")
    check(
        abs(D(m["initial"]) + sum(D(t["net"]) for t in trades) - D(m["equity"])) <= D("1e-10"),
        "ledger",
    )
    if not trades:
        check(m["win_rate"] is None and m["profit_factor"] is None, "empty sample")
    if len(trades) < 2:
        check(result["monte"]["reason"] == "样本不足", "bootstrap eligibility")
    print(name, "OK", len(table), "accounts", len(trades), "trades", evidence["checksum"])


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("verify_history5.py directory name [name...]")
    for label in sys.argv[2:]:
        verify(sys.argv[1], label)
