import { makeThemeFixture } from "./theme-fixture.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { runInNewContext } from "node:vm";
import ts from "typescript";
import * as ai from "../src/aiAnalysis.ts";

const tick = 1800000000000;
const report = {
  report_id: "a".repeat(64), snapshot_id: "b".repeat(64),
  schema_version: "ai-report-1", prompt_version: "phase7-1",
  provider: "local", model: null, generated_at: tick, data_as_of: tick - 2,
  expires_at: tick + 10000, validation_status: "rule", fallback_reason: null,
  sections: [
    { id: "quality", title: "行情质量", text: "部分数据不可用" },
    { id: "risk", title: "风险阻断", text: "暂停发布策略" },
  ], source_references: ["quality", "risk"],
};
const ready = { provider: "openai", enabled: true, model: "test-model", reason: null,
  usage: { requests: 1, daily_remaining: "0.1", monthly_remaining: "1", simulated: 1, real: 0 },
  cache_ttl_seconds: 10 };
const running = { id: "c".repeat(64), state: "running", report_id: null, reason: null };

test("validated local, AI, fallback, mock and expired reports retain provenance", () => {
  assert.equal(ai.aiReport(report).provider, "local");
  assert.equal(ai.aiReport({ ...report, validation_status: "fallback", fallback_reason: "timeout" }).provider, "local");
  assert.equal(ai.aiReport({ ...report, provider: "openai", validation_status: "verified", model: "test-model" }).provider, "openai");
  assert.equal(ai.aiProviderLabel("mock"), "模拟 AI，仅测试");
  assert.equal(ai.freshAiReport(report, tick + 9999), true);
  assert.equal(ai.freshAiReport(report, tick + 10000), false);
  assert.equal(ai.freshAiReport(report, tick - 10000), false);
});
test("rejects fake report source, unknown schema, missing sections, bad timestamps and roll-forward cursors", () => {
  for (const patch of [
    { snapshot_id: "../../foo" }, { schema_version: "v9" }, { data_as_of: Infinity },
    { provider: "openai", validation_status: "rule" }, { provider: "mock", validation_status: "verified" },
    { generated_at: report.data_as_of - 1 }, { sections: [] }, { source_references: ["quality", "unknown"] },
    { sections: [{ id: "nice", title: "x", text: "x".repeat(4001) }] },
    { sections: [{ id: "injection", title: "\u202eabc", text: "text" }] },
  ]) assert.throws(() => ai.aiReport({ ...report, ...patch }));
  assert.throws(() => ai.aiHistory({ items: [report, report], next: null }));
  assert.throws(() => ai.aiHistory({ items: [], next: tick }, tick));
  assert.equal(ai.aiHistory({ items: [report], next: tick }, tick + 1).next, tick);
});
test("request readiness and payload redaction are not inferred from model or budget fields", () => {
  for (const disabled of [{ ...ready, enabled: false }, { ...ready, provider: "local" }])
    assert.equal(ai.mayRequestAi(ai.aiStatus(disabled)), false);
  const open = ai.aiStatus({ ...ready, private_config: "unwanted" });
  assert.equal(ai.mayRequestAi(open), true);
  assert.equal(Object.hasOwn(open, "private_config"), false);
  assert.throws(() => ai.aiStatus({ ...ready, usage: { ...ready.usage, daily_remaining: "Infinity" } }));
  assert.equal(ai.activeAiJob(ai.aiJob(running)), true);
  assert.equal(ai.activeAiJob(ai.aiJob({ ...running, state: "cancelled" })), false);
  assert.throws(() => ai.aiJob({ ...running, state: "complete" }));
  assert.throws(() => ai.aiJob({ ...running, id: "https://external.invalid" }));
});
test("request gate blocks concurrent clicks, handles timeout and quarantines aborted generations", () => {
  const gate = new ai.AiRequestGate();
  const old = gate.begin();
  assert.ok(old);
  assert.equal(gate.begin(), undefined);
  old.abort();
  assert.equal(gate.valid(old), false);
  assert.equal(gate.owns(old), true);
  gate.finish(old);
  const next = gate.begin();
  gate.reset();
  const latest = gate.begin();
  gate.finish(next);
  assert.equal(gate.valid(latest), true);
  assert.equal(next.signal.aborted, true);
});

const transform = (source) => ts.transpileModule(readFileSync(new URL(source, import.meta.url), "utf8"), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const code = transform("../src/AiPanel.tsx") + "\nexports.testReportSession = ReportSession;";
const pendingCode = transform("../src/aiPending.ts");
const defaultDevice = { origin: "https://one.example", token: "1".repeat(64) };
function setup(external = false, saved = new Map(), device = defaultDevice, study, hooksOptions = {}) {
  const cells = [];
  const requests = [];
  const focus = [];
  const effects = [];
  const timers = [];
  let appChange;
  let i = 0;
  let now = tick;
  let nonce = 0xab;
  const hooks = {
    useState: (initial) => {
      const n = i++;
      if (!cells.hasOwnProperty(n)) cells[n] = typeof initial === "function" ? initial() : initial;
      return [cells[n], (x) => { cells[n] = typeof x === "function" ? x(cells[n]) : x; }];
    },
    useRef: (value) => {
      const n = i++;
      return cells[n] ?? (cells[n] = { current: value });
    },
    useEffect: (effect) => effects.push(effect),
    useCallback: (fn) => fn,
  };
  const module = {};
  const pending = {};
  const jsx = (kind, props) => ({ kind, props });
  const secure = {
    getItem: () => JSON.stringify({ external, preview: true }),
    getItemAsync: async (key) => saved.get(key) ?? null,
    setItemAsync: async (key, value) => {
      await hooksOptions.beforeWrite?.();
      saved.set(key, value);
    },
    deleteItemAsync: async (key) => { saved.delete(key); },
  };
  runInNewContext(pendingCode, {
    exports: pending, Date: { now: () => now },
    require: (name) => ({
      "expo-crypto": {
        CryptoDigestAlgorithm: { SHA256: "SHA256" },
        digestStringAsync: async (_, value) => createHash("sha256").update(value).digest("hex"),
        getRandomBytesAsync: async (length) => Uint8Array.from({ length }, () => nonce++ & 255),
      },
      "expo-secure-store": secure,
      "./aiAnalysis": ai,
    }[name]),
  });
  runInNewContext(code, {
    exports: module, Date: { now: () => now },
    setTimeout: (fn) => timers.push(fn) - 1,
    clearTimeout: (i) => { timers[i] = undefined; },
    require: (name) => ({
      "react": hooks,
      "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: Symbol("Fragment") },
      "react-native": {
        StyleSheet: { create: (styles) => styles, hairlineWidth: 1 },
        AppState: { currentState: "active", addEventListener: (_, f) => { appChange = f; return { remove() {} }; } },
      },
      "expo-router": { useFocusEffect: (f) => focus.push(f) },
      "expo-clipboard": {},
      "expo-secure-store": secure,
      "./plans": { call: (_, path, ctrl, body, scope) => {
        assert.equal(scope, "ai");
        return new Promise((resolve, reject) => requests.push({ path, ctrl, body, resolve, reject }));
      }},
      "./aiAnalysis": ai,
      "./theme": makeThemeFixture(),
      "./aiPending": pending,
    }[name]),
  });
  const rerender = () => { i = 0; return module.useAiPanel(device, study); };
  const renderPanel = () => { i = 0; return module.testReportSession({ device, study }); };
  return { renderPanel, rerender, requests, saved, start: () => focus[0](), go: (value) => appChange(value),
    advance: (ms) => { now += ms; },
    poll: () => { rerender(); effects.at(-1)(); timers.at(-1)(); } };
}
const flush = () => new Promise((resolve) => setImmediate(resolve));
test("actual analysis hook runs only reads on focus, ignores delayed old results and resumes", async () => {
  const app = setup();
  app.rerender();
  const done = app.start();
  try {
    assert.deepEqual(app.requests.map((r) => r.path), ["local", "status"]);
    app.go("background");
    assert.ok(app.requests[0].ctrl.signal.aborted);
    app.go("active");
    assert.deepEqual(app.requests.map((r) => r.path), ["local", "status", "local", "status"]);
    app.requests[2].resolve({ report });
    app.requests[3].resolve(ready);
    await flush();
    app.requests[0].resolve({ report: { ...report, report_id: "d".repeat(64) } });
    app.requests[1].resolve(ready);
    await flush();
    const v = app.rerender();
    assert.equal(v.current.report_id, report.report_id);
    v.requestReport();
    assert.equal(app.requests.length, 4);
  } finally { done(); }
});
test("actual manual entry blocks duplicate requests and dispatches explicit cancellation", async () => {
  const app = setup(true);
  app.rerender();
  const done = app.start();
  try {
    app.requests[0].resolve({ report });
    app.requests[1].resolve(ready);
    await flush();
    const current = app.rerender();
    current.requestReport();
    current.requestReport();
    await flush();
    assert.deepEqual(app.requests.map((x) => x.path), ["local", "status", "reports"]);
    assert.equal(app.requests[2].body.snapshot_id, report.snapshot_id);
    assert.match(app.requests[2].body.request_id, /^[a-f0-9]{64}$/);
    assert.equal(JSON.parse(Array.from(app.saved.values())[0]).request_id, app.requests[2].body.request_id);
    app.requests[2].resolve({ job: running });
    await flush();
    assert.equal(app.rerender().job.state, "running");
    app.rerender().cancel();
    assert.equal(app.requests[3].path, "jobs/" + running.id + "/cancel");
    app.requests[3].resolve({ job: { ...running, state: "cancelled" } });
    await flush();
    assert.equal(app.rerender().job.state, "cancelled");
    assert.equal(app.saved.size, 0);
  } finally { done(); }
});

test("data-validated result refresh after a pending AI job cannot be overwritten by older content", async () => {
  const app = setup(true);
  app.rerender();
  const done = app.start();
  try {
    app.requests[0].resolve({ report });
    app.requests[1].resolve(ready);
    await flush();
    app.rerender().requestReport();
    await flush();
    app.requests[2].resolve({ job: running });
    await flush();
    app.rerender().refresh();
    const newer = { ...report, report_id: "d".repeat(64), snapshot_id: "e".repeat(64) };
    app.requests[3].resolve({ report: newer });
    app.requests[4].resolve(ready);
    await flush();
    assert.equal(app.rerender().current.report_id, newer.report_id);
    // The old job is still tracked but the new market report owns the main view.
    assert.equal(app.rerender().job.id, running.id);
    app.poll();
    const old = { ...report, report_id: "f".repeat(64), provider: "openai", model: "test-model", validation_status: "verified" };
    assert.equal(app.requests[5].path, "jobs/by-request/" + app.requests[2].body.request_id);
    app.requests[5].resolve({ job: { ...running, state: "complete", report_id: old.report_id } });
    await flush();
    assert.equal(app.requests[6].path, "reports/" + old.report_id + "?current=true");
    app.requests[6].resolve({ report: old });
    await flush();
    assert.equal(app.rerender().job.state, "complete");
    assert.equal(app.rerender().current.report_id, newer.report_id);
  } finally { done(); }
});


async function foreground(app) {
  const initial = app.requests.length;
  app.rerender();
  const close = app.start();
  app.requests[initial].resolve({ report });
  app.requests[initial + 1].resolve(ready);
  await flush();
  assert.equal(app.rerender().restored, true);
  return close;
}

test("ordinary background before POST acknowledgement recovers read-only, then cancels", async () => {
  const app = setup(true);
  const done = await foreground(app);
  try {
    app.rerender().requestReport();
    await flush();
    const sent = app.requests[2];
    app.go("background");
    assert.equal(sent.ctrl.signal.aborted, true);
    sent.resolve({ job: running });
    await flush();
    app.go("active");
    app.requests[3].resolve({ report });
    app.requests[4].resolve(ready);
    await flush();
    assert.equal(app.rerender().job, undefined);
    app.poll();
    assert.equal(app.requests[5].path, "jobs/by-request/" + sent.body.request_id);
    assert.equal(app.requests[5].body, undefined);
    app.requests[5].resolve({ job: running });
    await flush();
    assert.equal(app.rerender().job.id, running.id);
    app.rerender().cancel();
    app.requests[6].resolve({ job: { ...running, state: "cancelled" } });
    await flush();
    assert.equal(app.saved.size, 0);
    assert.equal(app.requests.filter((x) => x.path === "reports").length, 1);
  } finally { done(); }
});

test("detail transport timeout cannot hide terminal state; retry remains read-only", async () => {
  const app = setup(true);
  const done = await foreground(app);
  try {
    app.rerender().requestReport();
    await flush();
    app.requests[2].resolve({ job: running });
    await flush();
    app.poll();
    const finished = { ...running, state: "complete", report_id: report.report_id };
    app.requests[3].resolve({ job: finished });
    await flush();
    assert.equal(app.rerender().job.state, "complete");
    assert.equal(app.saved.size, 0);
    app.requests[4].ctrl.abort();
    app.requests[4].reject(Error("transport timeout"));
    await flush();
    let result = app.rerender();
    assert.equal(result.error, "");
    assert.equal(result.detailRetry.id, running.id);
    assert.equal(result.local, true);
    result.retryCompleted();
    assert.equal(app.requests[5].path, "reports/" + report.report_id + "?current=true");
    assert.equal(app.requests[5].body, undefined);
    app.requests[5].resolve({ report });
    await flush();
    result = app.rerender();
    assert.equal(result.detailRetry, undefined);
    assert.equal(result.job.state, "complete");
    assert.equal(app.requests.filter((x) => x.path === "reports").length, 1);
  } finally { done(); }
});

test("fresh session recovers only the matching server, token and market or backtest scope", async () => {
  const app = setup(true);
  const first = await foreground(app);
  app.rerender().requestReport();
  await flush();
  const sent = app.requests[2], stored = JSON.parse([...app.saved.values()][0]);
  assert.deepEqual(Object.keys(stored).sort(), ["created_at", "request_id", "snapshot_id"]);
  first();
  for (const [device, study] of [
    [{ ...defaultDevice, origin: "https://two.example" }, undefined],
    [{ ...defaultDevice, token: "2".repeat(64) }, undefined],
    [defaultDevice, "another-study"],
  ]) {
    const other = setup(true, app.saved, device, study);
    const close = await foreground(other);
    assert.equal(other.rerender().pending, undefined);
    assert.equal(other.requests.length, 2);
    close();
  }
  const same = setup(true, app.saved);
  const close = await foreground(same);
  try {
    assert.equal(same.rerender().pending.request_id, sent.body.request_id);
    same.poll();
    assert.equal(same.requests[2].path, "jobs/by-request/" + sent.body.request_id);
    assert.equal(same.requests[2].body, undefined);
  } finally { close(); }
});

test("missing job expiry requires a successful private lookup, permits only an explicit new request", async () => {
  const app = setup(true);
  const done = await foreground(app);
  try {
    app.rerender().requestReport();
    await flush();
    app.requests[2].reject(Error("lost acknowledgement"));
    await flush();
    app.rerender().recover();
    app.requests[3].resolve({ job: null });
    await flush();
    assert.equal(app.rerender().pending.request_id, app.requests[2].body.request_id);
    app.advance(120_000);
    app.rerender().recover();
    app.requests[4].reject(Error("offline beyond wait window"));
    await flush();
    assert.equal(app.saved.size, 1);
    app.rerender().recover();
    app.requests[5].resolve({ job: null });
    await flush();
    assert.equal(app.rerender().pending, undefined);
    assert.equal(app.saved.size, 0);
    assert.equal(app.requests.filter((x) => x.path === "reports").length, 1);
    app.rerender().refresh();
    const newReport = { ...report, generated_at: tick + 120_000, expires_at: tick + 121_000 };
    app.requests[6].resolve({ report: newReport });
    app.requests[7].resolve(ready);
    await flush();
    app.rerender().requestReport();
    await flush();
    assert.equal(app.requests.filter((x) => x.path === "reports").length, 2);
    assert.notEqual(app.requests[8].body.request_id, app.requests[2].body.request_id);
  } finally { done(); }
});

test("failed local persistence does not send a manual AI request", async () => {
  const app = setup(true, new Map(), defaultDevice, undefined, {
    beforeWrite: async () => { throw Error("secure storage write failed"); },
  });
  const done = await foreground(app);
  try {
    app.rerender().requestReport();
    await flush();
    assert.equal(app.requests.length, 2);
    assert.equal(app.rerender().pending, undefined);
  } finally { done(); }
});


function labeled(nodes, label) {
  if (Array.isArray(nodes)) return nodes.flatMap((item) => labeled(item, label));
  if (!nodes || typeof nodes !== "object" || !nodes.props) return [];
  return (nodes.props.label === label ? [nodes.props] : []).concat(labeled(nodes.props.children, label));
}
test("rendered report controls disable resend while waiting and expose read-only recovery", async () => {
  const app = setup(true);
  const done = await foreground(app);
  try {
    let tree = app.renderPanel();
    const request = labeled(tree, "请求 AI 解释")[0];
    assert.equal(request.disabled, false);
    request.onPress();
    await flush();
    app.requests[2].reject(Error("ordinary interruption"));
    await flush();
    tree = app.renderPanel();
    assert.equal(labeled(tree, "请求 AI 解释").length, 0);
    const recover = labeled(tree, "核对先前请求")[0];
    assert.equal(recover.disabled, false);
    recover.onPress();
    assert.equal(app.requests[3].path, "jobs/by-request/" + app.requests[2].body.request_id);
    assert.equal(app.requests[3].body, undefined);
  } finally { done(); }
});
