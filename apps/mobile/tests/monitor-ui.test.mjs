import { makeThemeFixture } from "./theme-fixture.mjs";
// Exercise the real React components against synthetic data. No native rendering claims.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as runtime from "react/jsx-runtime";
import ts from "typescript";
import * as notices from "../src/notices.ts";
import * as strategy from "../src/strategy.ts";

const host = ({ children, value, accessibilityLabel }) =>
  React.createElement("div", null, accessibilityLabel, value, children);
const native = {
  StyleSheet: { create: (x) => x },
  Text: host,
  View: host,
  TextInput: host,
  Pressable: host,
  Modal: host,
  ScrollView: host,
};
const Plans = React.createContext({ time: 1000, device: {}, active: [] });
function component(name, extra = "") {
  const code = ts.transpileModule(
    readFileSync(new URL("../src/" + name + ".tsx", import.meta.url), "utf8") +
      extra,
    {
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        jsx: ts.JsxEmit.ReactJSX,
        module: ts.ModuleKind.CommonJS,
      },
    },
  ).outputText;
  const modules = {
    react: React,
    "react/jsx-runtime": runtime,
    "react-native": native,
    "./theme": makeThemeFixture(),
    "./plans": { Plans },
    "./local": {},
    "./notices": notices,
    "./strategy": strategy,
    "expo-router": { useFocusEffect: () => {} },
  };
  const out = {};
  runInNewContext(code, { exports: out, require: (k) => modules[k] ?? {} });
  return out;
}
const ui = component("Monitor", "\nexport {Watch,Options,RuleEditor,Content};");
const x = {
  tasks: { monitor: true, strategy: true },
  config: {
    running: true,
    seconds: 5,
    signal_cooldown: 300,
    retention_days: 0,
  },
  time: 1000,
  observed: 1000,
  unread: 2,
  risk: 3,
  freshness: "live",
  preferences: { start: 0, end: 0, minimum: 1, cooldown: 60, score: 60 },
};
function render(view, props = {}, snapshot = x) {
  return renderToStaticMarkup(
    React.createElement(
      ui.Watch.Provider,
      { value: { snapshot, access: "已拒绝或撤销" } },
      React.createElement(view, props),
    ),
  );
}
test("home shows authorized risk, unread and stale fallback", () => {
  const html = render(ui.MonitorCard);
  assert.match(html, /高风险/);
  assert.match(html, /消息中心 · 2/);
  const stale = render(ui.MonitorCard, {}, { ...x, time: -50000 });
  assert.match(stale, /状态未知/);
  assert.doesNotMatch(stale, /高风险/);
});
test("preferences, price editor, inbox filters and strategy navigation render", () => {
  assert.match(render(ui.Options, { x }), /已拒绝或撤销/);
  for (const name of Object.values(notices.modes))
    assert.ok(render(ui.RuleEditor).includes(name));
  assert.match(render(ui.Content, { page: { tab: "messages" } }), /全部已读/);
  const html = render(component("StrategyPanel").StrategyList);
  assert.match(html, /等待入场/);
  assert.match(html, /历史/);
  assert.match(html, /暂无记录/);
});
