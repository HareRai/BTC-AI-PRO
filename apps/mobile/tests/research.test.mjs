import { test } from "node:test";
import assert from "node:assert/strict";
import {
  defaults,
  day,
  settings,
  metric,
  utc,
  histogram,
  entryLabel,
  executionNote,
  incidentPage,
  validateGrid,
  verify,
} from "../src/research.ts";
import { names, profile } from "../src/strategy.ts";
const end = utc("2026-12-20");
const form = { ...defaults, start: "2026-11-20", end: "2026-12-20" };
test("private study dates, budget and chronological partitions", () => {
  const study = settings(form, end);
  assert.throws(() => validateGrid("rsi", study.grid));
  validateGrid("rsi", [10, 16, 2]);
  assert.equal(settings({ ...form, slip_size: "3" }, end).slip_size, 3);
  assert.equal(study.end - study.start, 30 * day);
  assert.equal(profile(form, names).enabled.length, 6);
  for (const change of [
    { start: "2026-02-30" },
    { start: form.end },
    { end: "2027-01-01" },
    { split: "2026-12-11,2026-11-22" },
    { grid: "1,100,1" },
    { stride: "1" },
    { simulations: "1001" },
    { leverage: "50" },
    { fee: "0", risk: "NaN" },
    { daily: "Infinity" },
    { slip_size: "0" },
  ])
    assert.throws(() => {
      const row = { ...form, ...change };
      settings(row, end);
      profile(row, names);
    });
});
test("null and empty evidence cannot become zero or fictitious trades", () => {
  for (const x of [null, "", undefined, Infinity, "NaN", true])
    assert.equal(metric(x), "—");
  assert.equal(metric(0), "0");
  assert.deepEqual(histogram([]), []);
  assert.deepEqual(
    histogram([1, 1]).map((x) => x.y),
    [2],
  );
  assert.equal(
    histogram([-1, 0, 1]).reduce((a, x) => a + x.y, 0),
    3,
  );
});
test("stale and wrong-job responses do not replace the selected result", () => {
  const row = { version: "0.5.0", time: end, id: "study" };
  verify(row, "study", end);
  assert.throws(() => verify(row, "other", end));
  assert.throws(() => verify(row, "study", end + 31000));
  assert.throws(() => verify({ ...row, version: "0.4.0" }, "study", end));
});
test("execution audit distinguishes a cancelled order, a stop and absent liquidity", () => {
  assert.match(executionNote({decision:"cancel_first"}), /撤单/);
  assert.match(executionNote({decision:"entry_then_stop"}), /入场后止损/);
  assert.match(executionNote({reason:"no_liquidity"}), /未成交/);
  assert.match(executionNote({decision:"defer"}), /暂缓/);
  assert.notEqual(entryLabel("open"),entryLabel("intrabar"));
  assert.notEqual(entryLabel(),entryLabel("open"));
});
test("no-trade event pages preserve rejected orders and tolerate old reports", () => {
  const items=Array.from({length:9},(_,i)=>({seq:i,decision:"cancel_first"}));
  assert.deepEqual(incidentPage(undefined,0),[]);
  assert.deepEqual(incidentPage(items,-1),[]);
  assert.deepEqual([...incidentPage(items,0), ...incidentPage(items,1)], items);
});
