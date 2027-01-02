import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import React from "react";
import * as jsx from "react/jsx-runtime";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import * as theme from "../src/themePreference.ts";
import { makeThemeFixture } from "./theme-fixture.mjs";

const read = (path) => readFileSync(new URL("../" + path, import.meta.url), "utf8");
const transpile = (source) => ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
}).outputText;

test("theme resolver follows Android unless explicitly overridden, with safe defaults", () => {
  for (const setting of [null, "", "system", "invalid"]) assert.equal(theme.readThemeMode(setting), "system");
  assert.equal(theme.resolveTheme("system", null), "dark");
  assert.equal(theme.resolveTheme("system", "light"), "light");
  assert.equal(theme.resolveTheme("system", "dark"), "dark");
  assert.equal(theme.resolveTheme(theme.readThemeMode("light"), "dark"), "light");
  assert.equal(theme.resolveTheme(theme.readThemeMode("dark"), "light"), "dark");
  assert.equal(JSON.parse(read("app.json")).expo.userInterfaceStyle, "automatic");
});

function luminance(hex) {
  const rgb = hex.match(/\w\w/g).map((s) => {
    const v = parseInt(s, 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
}
test("surface, input, tab and status text retain at least 4.5:1 contrast", () => {
  for (const [mode, p] of Object.entries(theme.palettes)) {
    for (const bg of ["background", "surface", "input", "navigation", "control", "selected"]) {
      for (const fg of ["text", "body", "muted", "accent", "danger", "warning"]) {
        const [low, high] = [luminance(p[bg]), luminance(p[fg])].sort((a, b) => a - b);
        assert.ok((high + 0.05) / (low + 0.05) >= 4.5, `${mode} ${bg}/${fg}`);
      }
    }
  }
});

const host = ({ children, style, accessibilityRole, accessibilityState }) => React.createElement(
  "div", { style, role: accessibilityRole, "aria-checked": accessibilityState?.checked }, children,
);
test("real settings component offers three accessible options and shows current selection", () => {
  const code = transpile(read("src/view.tsx") + "\nexport { AppearanceSettings };");
  for (const [mode, label] of theme.themeOptions) {
    const out = {};
    const modules = {
      react: React, "react/jsx-runtime": jsx, "./themePreference": theme,
      "./theme": makeThemeFixture("light", mode),
      "react-native": { Text: host, View: host, Pressable: host, StyleSheet: { create: (x) => x } },
    };
    runInNewContext(code, { exports: out, require: (name) => modules[name] ?? {} });
    const markup = renderToStaticMarkup(React.createElement(out.AppearanceSettings));
    assert.match(markup, /跟随系统/);
    assert.match(markup, /浅色/);
    assert.match(markup, /深色/);
    assert.equal((markup.match(/aria-checked="true"/g) ?? []).length, 1);
    assert.match(markup, new RegExp('aria-checked="true"[^>]*><div[^>]*>' + label));
  }
});

test("the actual preference provider applies Android changes, persists the last selection and ignores stale hydration", async () => {
  let current = "dark", context, storageKey, loaded, nextState, writes = [];
  let cleanups = [], effects, i;
  const states = [], refs = [];
  const native = { Appearance: { setColorScheme: (next) => { native.applied = next; } }, useColorScheme: () => current };
  const hooks = {
    createContext: (v) => ({ Provider: Symbol("Provider"), v }),
    useContext: (x) => x.v,
    useState: (init) => { const n = i++; states[n] ??= init; return [states[n], (next) => { states[n] = next; }]; },
    useRef: (init) => (refs[i++] ??= { current: init }),
    useCallback: (fn) => fn,
    useEffect: (fn, deps) => { const n = i++; if (!states[n] || deps.some((x, j) => x !== states[n][j])) {
      states[n] = deps; effects.push(() => { cleanups[n]?.(); cleanups[n] = fn(); });
    }},
  };
  const ui = {};
  const kv = {
    getItemAsync: (k) => { storageKey = k; return new Promise((resolve) => { loaded = resolve; }); },
    setItemAsync: async (k, value) => { assert.equal(k, storageKey); writes.push(value); },
  };
  const modules = {
    react: hooks, "react-native": native, "./themePreference": theme,
    "react/jsx-runtime": { jsx: (_, props) => props },
    "expo-secure-store": kv, "expo-system-ui": { setBackgroundColorAsync: async () => {} },
  };
  runInNewContext(transpile(read("src/theme.tsx")), { exports: ui, require: (k) => modules[k] });
  function render() {
    effects = []; i = 0;
    context = ui.AppearanceProvider({}).value;
    effects.forEach((fn) => fn());
    return context;
  }
  assert.equal(render().colorScheme, "dark");
  current = "light";
  assert.equal(render().colorScheme, "light");
  nextState = context.setMode("dark");
  loaded("light");
  await nextState;
  assert.equal(render().colorScheme, "dark");
  assert.equal(native.applied, "dark");
  await Promise.all([context.setMode("light"), context.setMode("system")]);
  assert.equal(render().colorScheme, "light");
  assert.equal(native.applied, "unspecified");
  assert.deepEqual(writes, ["dark", "light", "system"]);
  // A new session reads the last saved choice and restores explicit mode.
  states.length = refs.length = cleanups.length = 0;
  render();
  loaded("dark");
  await Promise.resolve();
  assert.equal(render().mode, "dark");
  assert.equal(render().colorScheme, "dark");
});

test("offline chart switches both ways without rebuilding the chart or replacing candles", () => {
  const calls = { charts: 0, prices: 0, options: [], candle: [] };
  const styles = {};
  const price = {
    setData: (rows) => { calls.prices++; calls.rows = rows; },
    applyOptions: (opts) => { calls.candle.push(opts); },
  };
  const volume = { setData() {}, applyOptions() {} };
  const chart = {
    addSeries: (kind) => kind === "price" ? price : volume,
    panes: () => [null, { setHeight() {} }],
    subscribeCrosshairMove() {},
    timeScale: () => ({ getVisibleLogicalRange() {}, scrollToRealTime() {} }),
    applyOptions: (opts) => { calls.options.push(opts); },
  };
  const document = { querySelector: () => ({}), body: { style: styles } };
  const lib = {
    createChart: () => { calls.charts++; return chart; },
    CandlestickSeries: "price", HistogramSeries: "volume", CrosshairMode: {},
    createSeriesMarkers: () => ({ setMarkers() {} }),
  };
  const window = {};
  const [, , code] = read("scripts/chart.html").split("<script>");
  runInNewContext(code.split("</script>")[0], { window, document, LightweightCharts: lib });
  window.renderBars("reset", [{ time: 123, open: 42, high: 43, low: 40, close: 41, volume: 20 }]);
  window.setChartTheme("light");
  assert.equal(styles.backgroundColor, "#f1f5f9");
  assert.equal(calls.candle.at(-1).downColor, "#ad2340");
  window.setChartTheme("invalid");
  window.setChartTheme("dark");
  assert.equal(calls.options.length, 2);
  assert.equal(styles.backgroundColor, "#0a111c");
  assert.equal(calls.charts, 1);
  assert.equal(calls.prices, 1);
  assert.equal(calls.rows[0].close, 41);
});
