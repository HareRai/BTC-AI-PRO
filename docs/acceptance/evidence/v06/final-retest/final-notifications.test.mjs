// Run a copy under apps/mobile/tests/ so imports resolve to the exact checkout.
// VM mocks Android permission, keystore and native delivery, never the application logic.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import ts from "typescript";
import * as notices from "../src/notices.ts";

const edge = Date.parse("2026-12-21T22:00:00Z");
const end = Date.parse("2026-12-22T06:00:00Z");
const p = {
  enabled: true, local: true, price: true, system: true, risk: true, critical: true,
  sound: true, vibration: false, start: 1320, end: 360, zone: "UTC", minimum: 0,
};
const row = {
  id: 1, title: "合成价格消息", target: null, category: "price",
  level: 1, sent: edge - 5000, expires: edge + 60000,
};
const nativeCode = ts.transpileModule(
  readFileSync(new URL("../src/local.ts", import.meta.url), "utf8"),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } },
).outputText;
function harness(at = edge - 1000) {
  const state = { at, requests: [], saved: null, checks: [] };
  const api = {};
  const mocks = {
    "./notices": notices,
    "react-native": { AppState: { currentState: "active" } },
    "expo-secure-store": {
      getItemAsync: async () => state.saved,
      setItemAsync: async (_, s) => { state.saved = s; },
    },
    "expo-notifications": {
      setNotificationHandler: (handler) => { state.present = handler.handleNotification; },
      AndroidImportance: { HIGH: 6 },
      AndroidNotificationVisibility: { PRIVATE: 2 },
      getPermissionsAsync: async () => {
        state.checks.push("permission");
        await state.onPermission?.();
        return { granted: true };
      },
      setNotificationChannelAsync: async () => {
        state.checks.push("channel");
        await state.onChannel?.();
      },
      scheduleNotificationAsync: async (request) => state.requests.push(request),
    },
  };
  runInNewContext(nativeCode, { exports: api, require: (k) => mocks[k], Date: { now: () => state.at } });
  return { state, api };
}
function exchange(at, preferences, recent, known = new Set()) {
  return notices.freshNotices({ time: at, preferences, recent }, known, at);
}
function evidence(label, at, expected, actual) {
  console.log(JSON.stringify({ label, at: new Date(at).toISOString(), expected, actual }));
  assert.deepEqual(actual, expected);
}

test("ordinary row written 21:59:55 and polled 22:00:05; inbox retained", async () => {
  const { state, api } = harness(edge + 5000);
  const inbox = [row];
  const selected = exchange(state.at, p, inbox);
  await api.local(selected, p, () => p);
  evidence("poll cross", state.at, [0, 0, 1], [selected.length, state.requests.length, inbox.length]);
  assert.equal(inbox[0], row);
});

for (const phase of ["Permission", "Channel"]) {
  test("crossing during awaited native " + phase, async () => {
    const { state, api } = harness();
    const selected = exchange(state.at, p, [row]);
    assert.equal(selected.length, 1);
    state["on" + phase] = async () => { state.at = edge + 1; };
    await api.local(selected, p, () => p);
    assert.deepEqual(state.checks, ["permission", "channel"]);
    evidence(phase, state.at, 0, state.requests.length);
  });
}

test("native presentation callback rechecks current clock and switches", async () => {
  const { state, api } = harness();
  let latest = p;
  const queued = [row, { ...row, id: 2, level: 4, category: "risk" },
    { ...row, id: 3, level: 4, category: "system" },
    { ...row, id: 4, level: 4, category: "system" }];
  await api.local(exchange(state.at, p, queued), p, () => latest);
  assert.equal(state.requests.length, 4);
  state.at = edge + 1;
  let result = await state.present({ request: state.requests[0] });
  evidence("presentation at quiet", state.at, [false, false, false],
    [result.shouldShowBanner, result.shouldShowList, result.shouldPlaySound]);
  result = await state.present({ request: state.requests[1] });
  evidence("critical exception", state.at, true, result.shouldShowBanner);
  latest = { ...p, enabled: false };
  result = await state.present({ request: state.requests[2] });
  evidence("master off despite critical", state.at, false, result.shouldShowBanner);
  latest = { ...p, system: false };
  result = await state.present({ request: state.requests[3] });
  evidence("category off despite critical", state.at, false, result.shouldShowBanner);
});

for (const [zone, at, quiet] of [
  ["UTC", edge - 1, false],
  ["UTC", edge, true],
  ["UTC", Date.parse("2026-12-22T00:00:00Z"), true],
  ["UTC", end - 1, true],
  ["UTC", end, false],
  ["Asia/Tokyo", Date.parse("2026-12-21T12:59:59.999Z"), false],
  ["Asia/Tokyo", Date.parse("2026-12-21T13:00:00Z"), true],
  ["Asia/Tokyo", Date.parse("2026-12-21T21:00:00Z"), false],
  ["America/New_York", Date.parse("2026-11-01T05:30:00Z"), true],
  ["America/New_York", Date.parse("2026-11-01T06:30:00Z"), true],
  ["America/New_York", Date.parse("2026-11-01T07:00:00Z"), false],
]) {
  test("native scheduling: "+zone+" "+new Date(at).toISOString(), async () => {
    const { state, api } = harness(at);
    const prefs = zone === "America/New_York" ? { ...p, zone, start: 60, end: 120 } : { ...p, zone };
    await api.local([{ ...row, sent: at - 500, expires: at + 60000 }], prefs, () => prefs);
    evidence(zone, at, quiet ? 0 : 1, state.requests.length);
  });
}

test("repeat/concurrent delivery and no quiet-end replay while message is fresh", async () => {
  const { state, api } = harness(end - 2);
  const m = { ...row, sent: end - 4000, expires: end + 60000 };
  const inbox = [m];
  const known = new Set();
  assert.deepEqual(exchange(state.at, p, inbox, known), []);
  await Promise.all([api.local([m], p, () => p), api.local([m], p, () => p)]);
  state.at = end + 2;
  assert.deepEqual(exchange(state.at, p, inbox, known), []);
  await api.local([m], p, () => p);
  evidence("no replay after quiet end", state.at, [0, 1], [state.requests.length, inbox.length]);
  const other = { ...m, id: 2 };
  await Promise.all([api.local([other], p, () => p), api.local([other], p, () => p)]);
  evidence("concurrent allowed notification", state.at, 1, state.requests.length);
});
