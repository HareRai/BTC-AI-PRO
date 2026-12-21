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
      setNotificationHandler: () => {},
      AndroidImportance: { HIGH: 6 },
      AndroidNotificationVisibility: { PRIVATE: 2 },
      setNotificationChannelAsync: async (id) => state.events.push(id),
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
  runInNewContext(code, { exports: api, require: (k) => mocks[k] });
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
  };
  const item = {
    id: 2,
    sent: Date.now(),
    category: "price",
    expires: Date.now() + 60000,
    title: "private",
  };
  const fire = () => api.local([item], p, () => true);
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
