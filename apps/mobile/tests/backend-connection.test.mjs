import { makeThemeFixture } from "./theme-fixture.mjs";
import * as themePreference from "../src/themePreference.ts";
// Synthetic transport and React renders. No claims about an actual host or phone.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as jsx from "react/jsx-runtime";
import ts from "typescript";
import * as quote from "../src/quote.ts";

function module(path, imports, globals = {}) {
  const output = {};
  runInNewContext(
    ts.transpileModule(readFileSync(new URL("../" + path, import.meta.url), "utf8"), {
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        jsx: ts.JsxEmit.ReactJSX,
        module: ts.ModuleKind.CommonJS,
      },
    }).outputText,
    { exports: output, require: (name) => name.endsWith("/theme") ? makeThemeFixture() : name === "./themePreference" ? themePreference : imports[name] ?? {}, AbortController, Error, setTimeout, clearTimeout, ...globals },
  );
  return output;
}
const { probeBackend, marketReader } = module("src/connection.ts", { "./quote": quote });
const origin = "https://personal.example";
const price = origin + "/api/v1/market/ticker";
const t0 = 1700000000000;
const signal = () => new AbortController().signal;
const ticker = (time, digits = "12.50") => ({ symbol: "BTC-USDT", source: "BingX", price: digits, time });
const response = (body, options = {}) => ({ ok: true, json: async () => body, ...options });

test("connection check verifies TLS origin, actual readiness and fresh venue, without credentials", async () => {
  const calls = [];
  const result = await probeBackend(
    " HTTPS://PERSONAL.EXAMPLE:443/ ",
    signal(),
    async (url, init) => {
      calls.push(url);
      assert.equal(init.redirect, "error");
      assert.equal(init.credentials, "omit");
      assert.equal(init.headers.Authorization, undefined);
      assert.equal(init.headers["Cache-Control"], "no-store");
      if (url.endsWith("/health")) return response({ status: "up", version: "1.0.0-rc.1" }, { url });
      if (url.endsWith("/ready")) return response({ status: "live", time: t0 }, { url });
      return response(ticker(t0), { url });
    },
    () => t0,
  );
  assert.deepEqual(calls, [origin + "/health", origin + "/ready", price]);
  assert.equal(result.version, "1.0.0-rc.1");
  assert.equal(result.tick.price, "12.50");
});

test("blank or malformed origins never issue requests", async () => {
  for (const bad of ["", "http://a.example", "https://a.example:0", "https://a.example:65536", "https://a..example", "https://a.example/key", "https://a.example@b.example", "https://a.example?secret=x"]) {
    let called = false;
    await assert.rejects(
      probeBackend(bad, signal(), async () => { called = true; }),
      /HTTPS/,
    );
    assert.equal(called, false);
  }
});

test("green HTTP alone does not pass readiness, redirects, version, or source checks", async () => {
  for (const [path, replacement, error] of [
    ["/health", response({ status: "up", version: "4.2.0" }), /版本不兼容/],
    ["/health", response({ status: "up", version: "0.7.0" }, { redirected: true }), /重定向/],
    ["/health", response({ status: "up", version: "0.7.0" }, { url: "https://different.example/health" }), /重定向/],
    ["/ready", response({ status: "live", time: t0 - 15001 }), /无效或过期/],
    ["/ready", response({}, { ok: false }), /未就绪/],
    ["/api/v1/market/ticker", response({ ...ticker(t0), source: "other" }), /来源异常/],
  ]) {
    await assert.rejects(
      probeBackend(origin, signal(), async (url) => {
        if (url === origin + path) return replacement;
        if (url.endsWith("/health")) return response({ status: "up", version: "0.7.0" });
        if (url.endsWith("/ready")) return response({ status: "live", time: t0 });
        return response(ticker(t0));
      }, () => t0),
      error,
    );
  }
});

test("backend outage falls back to fixed public quote, backs off and rejoins backend automatically", async () => {
  const calls = [];
  let now = t0, working = true;
  const read = marketReader(origin, async (url, init) => {
    calls.push(url);
    assert.equal(init.credentials, "omit");
    assert.equal(init.headers.Authorization, undefined);
    if (url === quote.exchange) return response({ code: 0, data: ticker(now, "11.25") });
    if (url.endsWith("/health")) return response({ status: "up", version: "0.7.0" }, { ok: working });
    return response(ticker(now));
  }, () => now);

  const start = await read(signal());
  assert.equal(start.mode, "backend");
  assert.equal(start.tick.price, "12.50");
  working = false;
  for (let i = 0; i < 2; i++) {
    const fallback = await read(signal());
    assert.equal(fallback.mode, "fallback");
    assert.equal(fallback.tick.price, "11.25");
    assert.equal(fallback.backendIssue, "后端健康检查失败");
    now += 5000;
  }
  const skip = calls.length;
  working = true;
  assert.equal((await read(signal())).mode, "fallback");
  assert.deepEqual(calls.slice(skip), [quote.exchange]);
  now += 5000;
  const restored = await read(signal());
  assert.equal(restored.mode, "backend");
  assert.equal(restored.backendIssue, undefined);
  assert.equal(restored.tick.price, "12.50");
  assert.deepEqual(calls.slice(-2), [origin + "/health", price]);
});

test("stale direct quote is never shown after upstream failure", async () => {
  const read = marketReader(origin, async (url) =>
    url === quote.exchange
      ? response({ code: 0, data: ticker(t0 - 15001) })
      : response({}, { ok: false }),
    () => t0,
  );
  const snapshot = await read(signal());
  assert.equal(snapshot.mode, "fallback");
  assert.equal(snapshot.tick, undefined);
  assert.match(snapshot.error, /过期/);
});

test("closed screen ignores late response and does not start fallback fetch", async () => {
  let resolve;
  const calls = [];
  const ctrl = new AbortController();
  const read = marketReader(origin, (url) => {
    calls.push(url);
    return new Promise((r) => { resolve = r; });
  }, () => t0);
  const pending = read(ctrl.signal);
  ctrl.abort();
  resolve(response({ status: "up", version: "0.7.0" }));
  await assert.rejects(pending, /取消/);
  assert.deepEqual(calls, [origin + "/health"]);
});

const host = ({ children, accessibilityLabel }) => React.createElement("div", {}, accessibilityLabel, children);
const marker = (label) => () => React.createElement("div", {}, label);
const Feed = React.createContext();
const native = { Pressable: host, TextInput: host, ScrollView: host, Text: host, View: host, StyleSheet: { create: (x) => x } };
const common = {
  react: React, "react/jsx-runtime": jsx, "react-native": native,
  "expo-constants": { __esModule: true, default: { expoConfig: { version: "1.0.0-rc.1" } } },
};
const { QuotePage, Settings, Page } = module("src/view.tsx", {
  ...common,
  "./origin": { origin, fixed: "" },
  "./plans": { Plans: React.createContext({}) },
  "./Monitor": { MonitorCard: marker("MOCK-MONITOR") },
  "./AiPanel": { AiSettings: marker("MOCK-AI-SETTINGS") },
  "./Chart": { Chart: marker("MOCK-CHART") },
  "./StrategyPanel": { RiskForm: marker("MOCK-RISK-FORM") },
  "./feed": { Feed, direct: false },
  "react-native-safe-area-context": { SafeAreaView: host },
});
function render(component, props, snapshot) {
  return renderToStaticMarkup(React.createElement(Feed.Provider, { value: snapshot }, React.createElement(component, props)));
}

test("market and analysis visibly distinguish private outage from direct price fallback", () => {
  const snapshot = { mode: "fallback", backendIssue: "后端健康检查失败", clock: t0, tick: ticker(t0) };
  const market = render(QuotePage, { market: true }, snapshot);
  assert.match(market, /直连备用/);
  assert.match(market, /12\.50/);
  assert.match(market, /不代表后端监控仍在运行/);
  assert.match(market, /后端健康检查失败/);
  assert.doesNotMatch(market, /MOCK-CHART|MOCK-MONITOR/);
  const settings = render(Settings, {}, snapshot);
  assert.match(settings, /v1\.0\.0-rc\.1/);
  assert.match(settings, /测试 HTTPS 连接/);
  assert.match(settings, /后端监控状态未知/);
  let enabled;
  const analysis = module("app/analysis.tsx", {
    ...common,
    "../src/view": { Page },
    "../src/feed": { Feed, direct: false },
    "../src/useAnalysis": { useReport: (value) => { enabled = value; return {}; } },
    "../src/AiPanel": { AiPanel: marker("MOCK-AI-REPORT") },
  }).default;
  const analysisView = render(analysis, {}, snapshot);
  assert.equal(enabled, false);
  assert.match(analysisView, /暂停展示当前分析/);
  assert.doesNotMatch(analysisView, /MOCK-AI-REPORT/);
  assert.match(render(QuotePage, { market: true }, { ...snapshot, mode: "backend" }), /MOCK-CHART/);
});

function timers() {
  let id = 0;
  const timeouts = new Map();
  const intervals = new Map();
  const register = (list) => (fn, delay) => list.set(++id, { fn, delay }) && id;
  const call = (list, delay, once) => {
    const item = [...list].find(([, entry]) => entry.delay === delay);
    assert.ok(item, "timer not found for " + delay);
    if (once) list.delete(item[0]);
    item[1].fn();
  };
  return {
    globals: {
      setTimeout: register(timeouts),
      clearTimeout: (i) => timeouts.delete(i),
      setInterval: register(intervals),
      clearInterval: (i) => intervals.delete(i),
    },
    fire: (delay) => call(timeouts, delay, true),
    step: (delay) => call(intervals, delay, false),
    size: () => timeouts.size + intervals.size,
  };
}

test("WSS accepts only fresh public ticker frames, backs off and ignores retired sockets", () => {
  const clock = timers(), events = [], sockets = [];
  const { marketSocket } = module("src/marketSocket.ts", { "./quote": quote }, clock.globals);
  const stop = marketSocket(origin, (notice) => events.push(notice), (url) => {
    assert.equal(url, "wss://personal.example/api/v1/market/ws");
    const socket = { closed: false, close() { this.closed = true; } };
    sockets.push(socket);
    return socket;
  }, () => t0);
  assert.deepEqual(events.map((e) => e.status), ["connecting"]);
  const first = sockets[0];
  for (const bad of [
    "bad JSON", " ".repeat(4097), JSON.stringify({ status: "live", ticker: ticker(t0 - 15001) }),
    JSON.stringify({ status: "live", ticker: { ...ticker(t0), source: "other" } }),
  ]) first.onmessage({ data: bad });
  assert.equal(events.length, 1);
  const good = JSON.stringify({ status: "live", ticker: ticker(t0) });
  first.onmessage({ data: good });
  assert.equal(events.at(-1).tick.price, "12.50");
  clock.fire(20000);
  assert.equal(first.closed, true);
  assert.equal(events.at(-1).status, "rest");
  first.onmessage({ data: good });
  assert.equal(events.at(-1).status, "rest");
  clock.fire(2000);
  const second = sockets[1];
  assert.equal(events.at(-1).status, "connecting");
  clock.fire(8000);
  assert.equal(second.closed, true);
  clock.fire(4000);
  const third = sockets[2];
  third.onmessage({ data: JSON.stringify({ status: "unavailable", reason: "stale" }) });
  assert.equal(events.at(-1).status, "rest");
  assert.equal(events.at(-1).tick, undefined);
  third.onmessage({ data: good });
  assert.equal(events.at(-1).status, "live");
  stop();
  assert.equal(third.closed, true);
  third.onmessage({ data: good });
  third.onclose();
  assert.equal(clock.size(), 0);
  assert.equal(events.length, 8);
});

test("actual foreground provider keeps newest WSS price, switches to public fallback, stops on background", async () => {
  const clock = timers(), pending = [], streams = [];
  let snapshot, cleanup, appState;
  const react = {
    ...React,
    useState: (init) => [
      init(),
      (update) => { snapshot = typeof update === "function" ? update(snapshot) : update; },
    ],
    useEffect: (start) => { cleanup = start(); },
  };
  const { Provider } = module("src/feed.tsx", {
    ...common,
    react,
    "./origin": { origin },
    "./quote": quote,
    "./connection": {
      marketReader: () => (signal) => new Promise((resolve) => pending.push({ signal, resolve })),
    },
    "./marketSocket": {
      marketSocket: (url, publish) => {
        assert.equal(url, origin);
        const state = { publish, closed: false };
        streams.push(state);
        return () => { state.closed = true; };
      },
    },
    "react-native": {
      AppState: {
        currentState: "active",
        addEventListener: (_, handler) => {
          appState = handler;
          return { remove() {} };
        },
      },
    },
  }, { ...clock.globals, Date: class extends Date { static now() { return t0; } } });
  const drained = () => new Promise((resolve) => setImmediate(resolve));
  Provider({});
  try {
    assert.equal(streams.length, 0);
    pending[0].resolve({ mode: "backend", clock: t0, tick: ticker(t0 - 1000), lag: 50 });
    await drained();
    assert.equal(snapshot.transport, "REST");
    assert.equal(streams.length, 1);
    streams[0].publish({ status: "live", tick: ticker(t0, "19") });
    assert.equal(snapshot.transport, "WSS");
    clock.fire(5000);
    pending[1].resolve({ mode: "backend", clock: t0, tick: ticker(t0 - 2000) });
    await drained();
    assert.equal(snapshot.tick.price, "19");
    clock.fire(5000);
    pending[2].resolve({ mode: "fallback", clock: t0, tick: ticker(t0, "22") });
    await drained();
    assert.equal(streams[0].closed, true);
    streams[0].publish({ status: "live", tick: ticker(t0, "50") });
    assert.equal(snapshot.mode, "fallback");
    assert.equal(snapshot.tick.price, "22");
    clock.fire(5000);
    appState("background");
    assert.equal(pending[3].signal.aborted, true);
    pending[3].resolve({ mode: "backend", clock: t0, tick: ticker(t0) });
    await drained();
    assert.equal(snapshot.tick, undefined);
    assert.equal(streams.length, 1);
    appState("active");
    pending[4].resolve({ mode: "backend", clock: t0, tick: ticker(t0) });
    await drained();
    assert.equal(snapshot.mode, "backend");
    assert.equal(streams.length, 2);
  } finally {
    cleanup?.();
  }
  assert.equal(streams[1].closed, true);
  assert.equal(clock.size(), 0);
});

test("direct foreground ticker suspends REST while live, resumes on outage, and closes on background", async () => {
  const clock = timers(), pending = [], streams = [];
  let snapshot, cleanup, appState, wall = t0, elapsed = 0;
  const react = {
    ...React,
    useState: (init) => [init(), (update) => { snapshot = typeof update === "function" ? update(snapshot) : update; }],
    useEffect: (start) => { cleanup = start(); },
  };
  const { Provider } = module("src/feed.tsx", {
    ...common, react,
    "./origin": { origin: "" }, "./quote": quote,
    expo: { requireOptionalNativeModule: () => ({ decode: () => "Ping" }) },
    "./connection": { marketReader: () => (signal) => new Promise((resolve) => pending.push({ signal, resolve })) },
    "./publicMarketSocket": {
      openPublicPrice: (decode, publish) => {
        assert.equal(decode([80]), "Ping");
        const state = { publish, closed: false };
        streams.push(state);
        return () => { state.closed = true; };
      },
    },
    "react-native": { AppState: { currentState: "active", addEventListener: (_, handler) => {
      appState = handler;
      return { remove() {} };
    } } },
  }, { ...clock.globals, Date: class extends Date { static now() { return wall; } },
    performance: { now: () => elapsed } });
  const drained = () => new Promise((resolve) => setImmediate(resolve));
  Provider({});
  try {
    assert.equal(streams.length, 1);
    streams[0].publish({ status: "live", tick: ticker(t0, "20"), clock: t0 });
    pending[0].resolve({ mode: "direct", clock: t0, tick: ticker(t0 - 1, "11") });
    await drained();
    assert.equal(snapshot.tick.price, "20");
    assert.equal(snapshot.transport, "WSS");
    wall += 5000; elapsed += 5000;
    clock.fire(5000);
    assert.equal(pending.length, 1);
    streams[0].publish({ status: "rest" });
    assert.equal(pending.length, 2);
    pending[1].resolve({ mode: "direct", clock: wall, tick: ticker(wall, "22") });
    await drained();
    assert.equal(snapshot.transport, "REST");
    assert.equal(snapshot.tick.price, "22");
    // A valid-looking push that is older than the accepted REST watermark
    // must not replace the REST price or keep the next REST request paused.
    streams[0].publish({ status: "live", tick: ticker(wall - 1, "19"), clock: wall });
    assert.equal(snapshot.tick.price, "22");
    assert.equal(snapshot.stream, "rest");
    wall += 5000; elapsed += 5000;
    clock.fire(5000);
    assert.equal(pending.length, 3);
    streams[0].publish({ status: "live", tick: ticker(wall, "23"), clock: wall });
    pending[2].resolve({ mode: "direct", clock: wall, tick: ticker(wall - 1, "21") });
    await drained();
    assert.equal(snapshot.tick.price, "23");
    assert.equal(snapshot.transport, "WSS");
    // A conflicting same-millisecond REST value is not evidence of a newer quote.
    streams[0].publish({ status: "rest" });
    assert.equal(pending.length, 4);
    pending[3].resolve({ mode: "direct", clock: wall, tick: ticker(wall, "99") });
    await drained();
    assert.equal(snapshot.tick.price, "23");
    appState("background");
    assert.equal(streams[0].closed, true);
    streams[0].publish({ status: "live", tick: ticker(t0, "30"), clock: t0 });
    assert.equal(snapshot.tick, undefined);
  } finally { cleanup?.(); }
  assert.equal(clock.size(), 0);
});
