"""Historical replay on a local copy of the real observation database only."""

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from app.analysis.service import Engine
from app.collector import Collector
from app.storage import database


def check(c, t, export):
    e = Engine()
    report = e.run(c, as_of=t)
    cold = e.elapsed
    assert report == e.run(c, as_of=t)
    assert not report["missing"]
    print(
        json.dumps(
            dict(
                as_of=t,
                cold_ms=cold,
                warm=e.metrics(),
                summary=report["summary"],
                groups=report["groups"],
                ends=report["timeframe_alignment"],
                score=report["trend_score"],
                version=report["config_version"],
            ),
            ensure_ascii=False,
        )
    )
    charts = {}
    for i, x in report["frames"].items():
        assert i in report["summary"]
        assert x["trend"]["label"] in report["summary"]
        q = x["indicators"]
        assert (
            f"{q['rsi']:.2f}" in x["analysis_reasons"][1]
            and f"{q['adx']:.2f}" in x["analysis_reasons"][0]
        )
        assert x["latest_confirmed_candle_time"] <= t and x["available_at"] <= t
        detail = e.run(c, i, t, True)
        assert detail["input_hash"] == x["input_hash"] and detail["series"][-1] == q
        for pivot in x["market_structure"]["pivots"]:
            assert pivot["time"] < pivot["confirmation_bar"] < pivot["confirmed_at"] <= t
        for zone in x["support_zones"] + x["resistance_zones"]:
            assert zone["low"] <= zone["center"] <= zone["high"] and zone["last_confirmed"] <= t
        charts[i] = detail
    if export:
        Path(export).write_text(json.dumps(charts, allow_nan=False))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        os.environ["BTC_DB"] = folder + "/copy.db"
        with (
            sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True) as src,
            sqlite3.connect(os.environ["BTC_DB"]) as dst,
        ):
            src.backup(dst)
        check(Collector(database()), int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None)
