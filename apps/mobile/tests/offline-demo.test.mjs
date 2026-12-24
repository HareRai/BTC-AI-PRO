import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as jsx from "react/jsx-runtime";
import ts from "typescript";
import { fixture } from "../src/demoFixture.ts";
import { makeThemeFixture } from "./theme-fixture.mjs";

const source = readFileSync(new URL("../src/OfflineDemo.tsx", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: {
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX,
}}).outputText;
function render(scene, palette) {
  const exports = {}, actions = [];
  const host = ({ children }) => React.createElement("div", null, children);
  const modules = {
    "react/jsx-runtime": jsx,
    "react-native": {
      Text: host, View: host, StyleSheet: { create: (s) => s },
      Pressable: (props) => { actions.push(props); return host(props); },
    },
    "./theme": makeThemeFixture(palette),
    "./demoFixture": { fixture },
  };
  runInNewContext(code, { exports, require: (name) => {
    assert.ok(Object.hasOwn(modules, name), "Unexpected demo runtime import: " + name);
    return modules[name];
  }, fetch: () => { assert.fail("Offline demo must not use network"); } });
  const picked = [];
  const html = renderToStaticMarkup(React.createElement(exports.OfflineDemo, {
    scene, onScene: (next) => picked.push(next), onExit: () => picked.push("exit"),
  }));
  return { html, actions, picked };
}
test("offline screen labels synthetic data and shows all eight periods and a non-executable sample", () => {
  for (const palette of ["dark", "light"]) {
    const { html, actions, picked } = render("plan", palette);
    assert.match(html, /模拟 · 非实时行情/);
    assert.match(html, /不可用于交易/);
    for (const period of ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"])
      assert.match(html, new RegExp(">" + period + "<"));
    assert.match(html, /入场区间：99\.9 – 100\.1/);
    assert.match(html, /止损：99/);
    assert.match(html, /分批止盈：101\.75 \/ 102\.58 \/ 103\.4/);
    assert.equal(actions.length, 4); // only exit and three scenarios
    assert.equal(actions.filter((x) => x.accessibilityState?.checked).length, 1);
    actions[2].onPress();
    actions[3].onPress();
    actions[0].onPress();
    assert.deepEqual(picked, ["wait", "stale", "exit"]);
  }
});
test("watch and stale scenes do not display any strategy levels; stale also hides indicators", () => {
  for (const [scene, reason] of [["wait", /入场条件不足/], ["stale", /行情过期触发风控阻断/]]) {
    const { html } = render(scene, "light");
    assert.match(html, /观望，不生成策略单/);
    assert.match(html, reason);
    assert.doesNotMatch(html, /入场区间|分批止盈|模拟策略单/);
    if (scene === "stale") {
      assert.equal((html.match(/>不可用</g) ?? []).length, 8);
      assert.doesNotMatch(html, /RSI|ADX|偏多/);
    }
  }
});

test("the strategy decision precedes all eight periods in every demo scene", () => {
  for (const [scene, decision] of [
    ["plan", "模拟策略单 ·"],
    ["wait", "示例中入场条件不足"],
    ["stale", "行情过期触发风控阻断"],
  ]) {
    const { html } = render(scene, "light");
    const notice = html.indexOf("模拟 · 非实时行情");
    const result = html.indexOf(decision);
    const indicators = html.indexOf("模拟 · 八周期分析");
    assert.ok(notice !== -1 && result !== -1 && indicators !== -1, scene);
    assert.ok(notice < result && result < indicators, scene);
  }
});
