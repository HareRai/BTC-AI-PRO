// Synthetic API payloads drive the real ReportView. This is not native-device evidence.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as jsx from "react/jsx-runtime";
import ts from "typescript";
import * as ai from "../src/aiAnalysis.ts";

const source = readFileSync(new URL("../src/AiPanel.tsx", import.meta.url), "utf8");
const code = ts.transpileModule(source + "\nexport { ReportView };", {
  compilerOptions: {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.CommonJS,
    jsx: ts.JsxEmit.ReactJSX,
  },
}).outputText;
const host = ({ children }) => React.createElement("div", null, children);
const modules = {
  react: React,
  "react/jsx-runtime": jsx,
  "react-native": {
    StyleSheet: { create: (x) => x, hairlineWidth: 1 },
    Text: host,
    View: host,
    Pressable: host,
  },
  "./aiAnalysis": ai,
};
const ui = {};
runInNewContext(code, {
  exports: ui,
  require: (name) => modules[name] ?? {},
});

const whole = "全区间历史胜率（比例）";
const cohorts = ["训练段（样本内）", "验证段", "留出段（样本外）"];
const parents = ["overview", "trend", "frame:1m", "frame:5m"];
const row = (scope, n, value) =>
  `${scope}（UTC 毫秒）1700000000000–1700100000000；模拟交易 ${n}；收益率（比例）不可用；最大回撤（比例）不可用；胜率（比例）${value}`;

function render(provider, text) {
  const section = { id: "backtest", title: "历史模拟与样本限制", text };
  const sections = [
    ...parents.map((id) => ({ id, title: "市场", text: "已验证数据" })),
    section,
  ];
  const at = 1700200000000;
  const report = ai.aiReport({
    report_id: "a".repeat(64),
    snapshot_id: "b".repeat(64),
    schema_version: "ai-report-1",
    prompt_version: "phase7-1",
    provider,
    model: provider === "mock" ? "mock" : null,
    generated_at: at,
    data_as_of: at - 1,
    expires_at: at + 10000,
    validation_status: provider === "mock" ? "verified" : "rule",
    fallback_reason: null,
    sections,
    source_references: sections.map((x) => x.id),
  });
  return renderToStaticMarkup(
    React.createElement(ui.ReportView, { report, historic: true, tell: () => {} }),
  );
}

for (const provider of ["local", "mock"]) {
  test(`${provider} backtest view keeps overall, in-sample, zero and holdout rates in their own scope`, () => {
    const full = whole + "0.4；不代表未来盈利概率";
    const train = row(cohorts[0], 2, "0.5");
    const validation = row(cohorts[1], 1, "0.0");
    const holdout = row(cohorts[2], 3, String(1 / 3));
    const html = render(provider, [full, train, validation, holdout].join("。"));
    assert.ok(html.includes(ai.aiProviderLabel(provider)));
    // Backtest evidence remains visible despite being after the collapsed preview.
    assert.ok(html.includes("历史模拟与样本限制"));
    for (const line of [full, train, validation, holdout]) assert.ok(html.includes(line), line);
    assert.doesNotMatch(html, /样本内历史胜率/);
    assert.doesNotMatch(html, /胜率（比例）不可用/);
  });

  test(`${provider} backtest view preserves an explicit unavailable rate without displaying it as zero`, () => {
    const full = whole + "0.4；不代表未来盈利概率";
    const train = row(cohorts[0], 2, "0.5");
    const validation = row(cohorts[1], 0, "不可用");
    const holdout = row(cohorts[2], 3, "不可用");
    const html = render(provider, [full, train, validation, holdout].join("。"));
    for (const line of [full, train, validation, holdout]) assert.ok(html.includes(line), line);
    assert.ok(!html.includes(row(cohorts[1], 0, "0.0")));
    assert.ok(!html.includes(row(cohorts[2], 3, "0.4")));
  });
}
