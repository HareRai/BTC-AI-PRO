// Native boundaries are fakes. No Android receipt is claimed.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import ts from "typescript";
import * as notices from "../src/notices.ts";

function harness() {
  const state = {
    permission: false,
    now: Date.now(),
    stored: null,
    events: [],
    requests: [],
    app: { currentState: "active" },
  };
  const mocks = {
    "./notices": notices,
    "react-native": { AppState: state.app },
    "expo-secure-store": {
      getItemAsync: async () => state.stored,
      setItemAsync: async (k, v) => {
        state.stored = v;
      },
    },
    "expo-notifications": {
      setNotificationHandler: (fn) => (state.handler = fn),
      AndroidImportance: { HIGH: 6 },
      AndroidNotificationVisibility: { PRIVATE: 2 },
      setNotificationChannelAsync: async (id) => {
        state.events.push(id);
        state.inChannel?.();
      },
      requestPermissionsAsync: async () => state.events.push("permission"),
      getPermissionsAsync: async () => ({
        granted: state.permission,
        canAskAgain: false,
      }),
      scheduleNotificationAsync: async (r) => state.requests.push(r),
      addNotificationResponseReceivedListener: (fn) => {
        state.callback = fn;
        return { remove() {} };
      },
      clearLastNotificationResponse: () => {},
      getLastNotificationResponse: () => null,
    },
  };
  const api = {};
  const code = ts.transpileModule(
    readFileSync(new URL("../src/local.ts", import.meta.url), "utf8"),
    {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
      },
    },
  ).outputText;
  runInNewContext(code, { exports: api, require: (k) => mocks[k], Date: { now: () => state.now } });
  return { state, api };
}
test("channel before permission, denial, revocation, background and persistent dedup", async () => {
  const { api, state } = harness();
  const p = {
    enabled: true,
    local: true,
    price: true,
    sound: true,
    vibration: false,
    start: 0, end: 0, zone: 'UTC', minimum: 0,
  };
  const item = {
    id: 2,
    sent: state.now,
    category: "price",
    expires: state.now + 60000,
    level: 1, target: null,
    title: "private",
  };
  const fire = () => api.local([item], p, () => p);
  await api.permission(p);
  assert.deepEqual(state.events, ["btc-10", "permission"]);
  await fire();
  assert.equal(state.requests.length, 0);
  state.permission = true;
  state.app.currentState = "background";
  await fire();
  assert.equal(state.requests.length, 0);
  state.app.currentState = "active";
  await fire();
  await fire();
  assert.equal(state.requests.length, 1);
  assert.equal(JSON.stringify(state.requests).includes("private"), false);
  item.id = 3;
  state.permission = false;
  await fire();
  assert.equal(state.requests.length, 1);
});
test("tap carries only message number and sent time", () => {
  const { api, state } = harness();
  const taps = [];
  api.listen((...x) => taps.push(x));
  for (const message of ["../secret", -1, 2])
    state.callback({
      notification: { request: { content: { data: { message, sent: 123 } } } },
    });
  assert.deepEqual(taps, [[2, 123]]);
});

test("actual schedule and native presentation both recheck the clock", async () => {
  const { api, state } = harness();
  const edge = Date.parse("2026-12-21T22:00:00Z");
  const p = { enabled: true, local: true, price: true, critical: true,
    sound: true, vibration: false, start: 1320, end: 360, zone: "UTC", minimum: 0 };
  const row = { id: 2, title: "test", target: null, category: "price",
    level: 1, sent: edge - 5000, expires: edge + 60000 };
  state.permission = true;
  state.now = edge - 1;
  state.inChannel = () => { state.now = edge + 1; };
  await api.local([row], p, () => p);
  assert.equal(state.requests.length, 0);
  assert.equal(JSON.parse(state.stored).length, 1);
  state.inChannel = undefined;
  state.now = edge - 1;
  let current = p;
  const queue = () => api.local([{ ...row, id: 3 }], p, () => current);
  await Promise.all([queue(), queue()]);
  assert.equal(state.requests.length, 1);
  state.now = edge + 1;
  const notification = { request: state.requests[0] };
  assert.equal((await state.handler.handleNotification(notification)).shouldShowBanner, false);
  await api.local([{ ...row, id: 4, level: 4 }], p, () => p);
  assert.equal(state.requests.length, 2);
  assert.equal((await state.handler.handleNotification({ request: state.requests[1] })).shouldShowBanner, true);
  state.now = edge - 1;
  state.inChannel = () => { current = { ...p, enabled: false }; };
  await api.local([{ ...row, id: 5 }], p, () => current);
  assert.equal(state.requests.length, 2);
});
