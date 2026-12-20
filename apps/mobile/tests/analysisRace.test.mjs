// Offline synthetic responses. Exercise the actual hook effect with delayed promises.
// Only the React lifecycle, native app-state and transport are stubbed.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import ts from "typescript";
import { aligned } from "../src/layers.ts";

test("rapid period and market revision changes discard delayed analysis even if abort is ignored", async () => {
  const requests = [];
  let result, cleanup, stateChange;
  const react = {
    useCallback: (fn) => fn,
    useState: (initial) =>
      initial === false
        ? [true, () => {}]
        : [
            result ?? initial,
            (next) => {
              result = next;
            },
          ],
    useEffect: (fn) => {
      cleanup = fn();
    },
  };
  const mocks = {
    react: react,
    "expo-router": { useFocusEffect: () => {} },
    "react-native": {
      AppState: {
        currentState: "active",
        addEventListener: (_, handler) => {
          stateChange = handler;
          return { remove() {} };
        },
      },
    },
    "./market": {
      request: (path, ctrl) =>
        new Promise((resolve) => requests.push({ path, ctrl, resolve })),
    },
  };
  const source = readFileSync(
    new URL("../src/useAnalysis.ts", import.meta.url),
    "utf8",
  );
  const code = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.CommonJS,
    },
  }).outputText;
  const hooks = {};
  runInNewContext(code, {
    exports: hooks,
    require: (k) => mocks[k],
    AbortController,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
  });
  const frame = (timeframe, version) => ({
    timeframe,
    data_version: version,
    analysis_time: Date.now(),
    analysis_validity: true,
    symbol: "BTC-USDT",
    exchange: "BingX",
    mode: "正式",
    preview: false,
    algorithm_version: "0.3.0",
    trend: { label: "横盘震荡" },
    market_structure: {},
    volume_analysis: {},
    volatility: {},
    indicators: {},
    support_zones: [],
    resistance_zones: [],
    divergences: [],
    analysis_reasons: [],
    risk_warnings: [],
  });
  const a = "a".repeat(64),
    b = "b".repeat(64);
  const finish = async (j, i, v) => {
    requests[j].resolve(frame(i, v));
    await new Promise((resolve) => setImmediate(resolve));
  };
  try {
    for (const [i, v] of [
      ["1m", a],
      ["1d", a],
      ["1m", a],
      ["1m", b],
    ]) {
      cleanup?.();
      assert.equal(hooks.useLayers(i, true, v).data, undefined);
    }
    await finish(3, "1m", b);
    assert.ok(aligned("1m", b, result.data));
    for (const j of [1, 0, 2]) {
      assert.ok(requests[j].ctrl.signal.aborted);
      await finish(j, j === 1 ? "1d" : "1m", a);
      assert.ok(aligned("1m", b, result.data));
    }
    stateChange("background");
    assert.equal(result.data, undefined);
    stateChange("active");
    await finish(4, "1d", a);
    assert.equal(result.data, undefined);
    assert.ok(result.error);
  } finally {
    cleanup?.();
  }
});
