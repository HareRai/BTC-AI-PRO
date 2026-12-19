import { test } from "node:test";
import assert from "node:assert/strict";
import { parseBar, revised } from "../src/bars.ts";
const fixture = {
  symbol: "BTC-USDT",
  time: 1740000000000,
  end: 1740000060000,
  requested: 1740000060001,
  updated: 1740000060002,
  interval: "1m",
  open: "2",
  high: "3",
  low: "1",
  close: "1",
  volume: "0",
  closed: true,
  quality: "confirmed",
};
test("chart validates before sending primitive values", () => {
  assert.equal(parseBar(fixture, "1m", 60000).time, 1740000000);
  for (const diff of [
    { symbol: "ETH" },
    { interval: "5m" },
    { low: "3" },
    { time: 1 },
    { open: "NaN" },
    { close: "1);alert()" },
    { closed: false },
  ])
    assert.throws(() => parseBar({ ...fixture, ...diff }, "1m", 60000));
});

test("all eight intervals obey UTC boundaries and reject old periods", () => {
  for (const [period, minutes] of Object.entries({
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
    "1w": 10080,
  })) {
    const step = minutes * 60000,
      offset = period === "1w" ? 345600000 : 0;
    const time = Math.floor((fixture.time - offset) / step) * step + offset;
    const row = {
      ...fixture,
      interval: period,
      time,
      end: time + step,
      requested: time + step,
      updated: time + step + 1,
    };
    assert.equal(parseBar(row, period, step).time, time / 1000);
    assert.throws(() =>
      parseBar({ ...row, time: time + 1, end: time + step + 1 }, period, step),
    );
    assert.throws(() => parseBar(row, period === "1m" ? "5m" : "1m", step));
  }
});

test("closed price and volume revisions require refresh but forming updates do not", () => {
  const r = parseBar(fixture, "1m", 60000);
  assert.ok(revised([r], [{ ...r, close: 2 }]));
  assert.ok(revised([r], [{ ...r, volume: 12 }]));
  assert.ok(!revised([{ ...r, closed: false }], [{ ...r, close: 2 }]));
  assert.ok(!revised([r], [r]));
});

test("reject unproven, disputed and crossed-close history", () => {
  for (const diff of [
    { requested: fixture.end - 1 },
    { requested: undefined },
    { updated: fixture.end },
    { quality: "disputed" },
    { quality: "pending" },
  ])
    assert.throws(() => parseBar({ ...fixture, ...diff }, "1m", 60000));
});
