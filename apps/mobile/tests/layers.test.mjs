// Synthetic bridge inputs. No network or exchange claims.
import { test } from "node:test";
import assert from "node:assert/strict";
import { layerData } from "../src/layers.ts";
const f = {
  series: [{ time: 1000, close: 1, volume: 1 }],
  support_zones: [
    { low: 1, high: 2, active: true },
    { low: 3, high: 4, active: false },
  ],
  resistance_zones: [],
  market_structure: {
    pivots: [
      { confirmation_bar: 2000, label: "HL" },
      { confirmation_bar: 1000, label: "<script>" },
    ],
  },
  divergences: [
    {
      confirmation_bar: 2000,
      indicator: "rsi",
      type: "常规顶背离",
      status: "潜在",
    },
    {
      confirmation_bar: 3000,
      indicator: "macd",
      type: "隐藏底背离",
      status: "已确认",
    },
  ],
};
test("confirmations and active zones only", () => {
  const payload = layerData(f);
  assert.deepEqual(payload.markers, [
    [2, "HL", 0],
    [3, "macd 隐藏底背离", 1],
  ]);
  assert.deepEqual(payload.zones, [[1, 2, 0]]);
});
test("reject unordered or oversized series, invalid indicator and nonnumeric values", () => {
  for (const series of [
    [],
    Array(501).fill(f.series[0]),
    [...f.series, ...f.series],
    [{ ...f.series[0], adx: NaN }],
    [{ ...f.series[0], close: "1" }],
  ])
    assert.throws(() => layerData({ ...f, series }));
});
