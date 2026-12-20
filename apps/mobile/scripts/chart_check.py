"""Optional offline browser check against a local BingX archive. This is not Android."""

import os

import json
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from playwright.sync_api import sync_playwright


def report(**values):
    print(json.dumps(dict(utc=datetime.now(UTC).isoformat(), **values)), flush=True)


def history(path, as_of=None):
    result = {}
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        for interval in "1m 5m 15m 30m 1h 4h 1d 1w".split():
            bars = []
            query = "SELECT body FROM candles WHERE i=? ORDER BY t"
            params = (interval,)
            if as_of is not None:
                query = """SELECT payload FROM analysis_versions WHERE i=? AND state='confirmed'
                    AND seen<=? AND (retired IS NULL OR retired>?) ORDER BY t"""
                params = (interval, as_of, as_of)
            for (body,) in db.execute(query, params):
                row = json.loads(body)
                bars.append(
                    dict(
                        time=row["time"] // 1000,
                        closed=True,
                        **{
                            k: float(row[k])
                            for k in ("open", "high", "low", "close", "volume")
                        },
                    )
                )
            assert len(bars) > 120
            result[interval] = bars
    return result


with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROME_PATH"), headless=True
    )
    page = browser.new_page(viewport={"width": 360, "height": 400}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: errors.append(r.url))
    page.set_content(
        json.JSONDecoder().raw_decode(
            Path("src/chartBundle.ts").read_text().split("=", 1)[1]
        )[0]
    )
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    data = history(sys.argv[1], int(sys.argv[4]) if len(sys.argv) > 4 else None)
    if len(sys.argv) > 3:
        import subprocess

        # Use the same mobile sanitization code and server outputs as the app.
        payloads = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "--experimental-strip-types",
                    "--input-type=module",
                    "-e",
                    """import {layerData} from './src/layers.ts';
import fs from 'node:fs';
const frames=JSON.parse(fs.readFileSync(process.argv[1]));
console.log(JSON.stringify(Object.fromEntries(Object.entries(frames).map(([i,f])=>[i,layerData(f)]))));""",
                    sys.argv[3],
                ]
            )
        )
        for interval, payload in payloads.items():
            end = payload["points"][-1]["time"] // 1000
            sample = [r for r in data[interval] if r["time"] <= end][-120:]
            page.evaluate(
                "([r,v])=>renderBars('reset',r,v)", [sample, payload["version"]]
            )
            for pane, count in (
                ("MACD", 10),
                ("RSI", 8),
                ("ATR", 8),
                ("ADX", 8),
                ("OBV", 8),
                ("成交量", 7),
            ):
                payload.update(
                    ma=50,
                    pane=pane,
                    layers=[
                        "SMA",
                        "EMA",
                        "布林带",
                        "VWAP",
                        "Supertrend",
                        "区域",
                        "结构",
                        "背离",
                    ],
                )
                page.evaluate("x=>window.layers(x)", payload)
                assert page.evaluate("plots.length") == count
                assert page.evaluate("bands.length") == 2 * len(payload["zones"])
                assert (
                    page.evaluate("plots[0].data().at(-1).value")
                    == payload["points"][-1]["sma50"]
                )
                assert page.evaluate("pins.markers().length") == sum(
                    t >= sample[0]["time"] for t, _, _ in payload["markers"]
                )
            # Synthetic overlay only, never a strategy published on archived data.
            page.evaluate("""x=>{
                x.layers.push("策略");
                x.plan={prices:Array.from({length:9},(_,i)=>x.points.at(-1).close+i),
                        expires:Date.now()+60000};
                window.layers(x);
            }""",payload)
            assert page.evaluate("bands.length")==2*len(payload["zones"])+9
            page.evaluate("overlay.plan.expires=0;draw()")
            assert page.evaluate("bands.length")==2*len(payload["zones"])
            page.evaluate("x=>{x.points.at(-1).close+=1;window.layers(x)}", payload)
            assert page.evaluate(
                "plots.length===0 && bands.length===0 && pins.markers().length===0"
            )
            # Explicit synthetic isolated faults over the real archived window.
            for field in ("open", "high", "low", "close", "volume", "time"):
                page.evaluate("x=>window.layers(x)", payload)
                assert page.evaluate("plots.length>0")
                page.evaluate(
                    "([x,k])=>{x.points.at(-2)[k]+=1;window.layers(x)}",
                    [payload, field],
                )
                assert page.evaluate(
                    "overlay===null&&!plots.length&&!bands.length&&!pins.markers().length"
                )
            page.evaluate("x=>window.layers(x)", payload)
            page.evaluate("renderBars('update',[], 'changed')")
            assert page.evaluate("!plots.length&&overlay===null")
            page.evaluate("x=>window.layers(x)", payload)
            assert page.evaluate("!plots.length&&overlay===null")
            page.evaluate(
                "([r,v])=>renderBars('reset',r,v)", [sample, payload["version"]]
            )
            page.evaluate("x=>window.layers(x)", payload)
            assert page.evaluate("plots.length>0")
            if interval != "1m":
                page.evaluate("x=>window.layers(x)", payloads["1m"])
                assert page.evaluate("!plots.length&&overlay===null")
            page.evaluate("window.layers(null)")
        report(
            syntheticMutations=["time", "open", "high", "low", "close", "volume"],
            versionChange=True,
            lateResponse=True,
            periodSwitch=True,
        )
        report(syntheticPlanLines=9, expiredHidden=True, overlays=True, panes=6, periods=len(payloads), mismatchCleared=True)
    session = page.context.new_cdp_session(page)
    for width in (320, 412, 640):
        page.set_viewport_size({"width": width, "height": 400})
        page.evaluate(
            "document.body.style.fontSize='" + ("19" if width == 412 else "13") + "px'"
        )
        for rows in data.values():
            page.evaluate("r=>renderBars('reset',r)", rows[-120:-1])
            page.evaluate("r=>renderBars('update',[r])", rows[-1])
            page.evaluate("r=>renderBars('older',r)", rows[:-120])
            assert page.evaluate("price.data().length") == len(rows)
        page.wait_for_timeout(400)
        page.mouse.move(135, 170)
        page.wait_for_timeout(120)
        assert page.evaluate("!!selected")
        before = page.evaluate("chart.timeScale().getVisibleLogicalRange()")
        page.mouse.down()
        page.mouse.move(220, 170, steps=10)
        page.mouse.up()
        page.wait_for_timeout(220)
        after = page.evaluate("chart.timeScale().getVisibleLogicalRange()")
        assert before != after
        page.mouse.wheel(0, -280)
        page.wait_for_timeout(250)
        zoom = page.evaluate("chart.timeScale().getVisibleLogicalRange()")
        assert abs((after["to"] - after["from"]) - (zoom["to"] - zoom["from"])) > 1
        page.evaluate("renderBars('home',[])")
        page.evaluate("renderBars('reset',[])")
        assert page.evaluate(
            "!price.data().length && !volume.data().length && !selected"
        )
        assert page.locator("#info").text_content() == "等待 K 线"
        assert not errors, errors
        report(
            cleared=True,
            width=width,
            periods=len(data),
            drag=True,
            wheel=True,
            crosshair=True,
        )
    t = time.monotonic()
    count = 0
    while time.monotonic() - t < duration:
        rows = data["1m"]
        page.evaluate("r=>renderBars('reset',r)", rows[:120])
        for batch in range(120, len(rows), 20):
            page.evaluate("r=>renderBars('update',r)", rows[batch : batch + 20])
            page.wait_for_timeout(100)
        assert page.evaluate("price.data().length") == len(rows)
        assert not errors, errors
        count += 1
        if count % 30 == 1:
            report(
                seconds=round(time.monotonic() - t),
                cycles=count,
                heap=session.send("Runtime.getHeapUsage")["usedSize"],
            )
    report(
        browser=browser.version,
        errors=errors,
        cycles=count,
        seconds=round(time.monotonic() - t),
    )
    browser.close()
