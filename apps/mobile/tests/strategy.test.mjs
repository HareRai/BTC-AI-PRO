// Synthetic UI contract tests only. These numbers do not represent market data.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  profile,
  validRecord,
  currentRows,
  currentCandidates,
  copyText,
  lines,
  sections,
  names,
} from "../src/strategy.ts";

const at = 1797724804000;
const form = {
  capital: "2000",
  cap: "20",
  risk: "1",
  min_rr: "1.1",
  notional: "1000",
  leverage: "1",
  fee: "0.06",
  slip: "0.1",
  funding: "0.1",
  max_rank: "90",
  max_active: "1",
  minutes: "10",
  tp1: "50",
  tp2: "30",
  tp3: "20",
};
function sample() {
  const snapshot = {
    id: "a".repeat(64),
    name: names[1],
    symbol: "BTC-USDT",
    exchange: "BingX",
    side: 1,
    risk_version: "linear-1",
    published: at,
    available: at - 1000,
    signal: at - 4000,
    market_time: at - 500,
    expires: at + 60000,
    mode: "限价区间",
    condition: "合成条件",
    stop_basis: "结构",
    cancel: "失效条件",
    grade: "较高风险",
    price: "101",
    reason: "单元测试",
    warnings: ["不保证成交"],
    validation: "校验示例",
    plan: {
      low: "100",
      high: "102",
      entry: "102",
      stop: "96",
      targets: ["110", "115", "120"],
      target_basis: "数学",
      deviation: "3",
    },
    risk: {
      quantity: "1",
      notional: "102",
      stop_loss: "6.1",
      utilization: "0.3",
      combined: "10",
      combined_rr: "1.3",
      shares: [50, 30, 20],
      fee_pct: "0.06",
      slip_pct: "0.1",
      funding_pct: "0.1",
      assumptions: "测试",
      outcomes: [1, 2, 3].map((x) => ({
        quantity: ["0.5", "0.3", "0.2"][x - 1],
        partial_net: "1",
        full_net: "2",
        net_rr: String(x),
        gross_rr: String(x + 1),
      })),
    },
    score: {
      total: 70,
      note: "非胜率",
      parts: [20, 15, 20, 15, 10, 10, 10].map((weight) => ({
        label: "测试",
        points: 10,
        weight,
        reason: "依据",
      })),
    },
    evidence: Object.fromEntries(
      ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"].map((x) => [
        x,
        {
          direction: "上涨",
          structure: "测试",
          volatility: "平稳",
          indicators: { adx: 20, rvol: 1 },
        },
      ]),
    ),
    algorithm: "0.4.0",
    analysis: "0.3.0",
    analysis_config: "old",
    config: "profile",
    input_hash: "b".repeat(64),
    versions: Object.fromEntries(
      ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"].map((k) => [
        k, k === "15m" ? "v1" : "v-" + k,
      ]),
    ),
    zone: [98, 99],
    room: 122,
  };
  const row = { state: "等待入场", note: "观察", updated: at, snapshot };
  return {
    ready: true,
    configured: true,
    as_of: at,
    time: at,
    active: [row],
    connection: "live",
    config_version: "profile",
  };
}
test("risk settings require explicit entries, precision and exact proportions", () => {
  assert.deepEqual(profile(form, names).shares, [50, 30, 20]);
  for (const k of Object.keys(form))
    for (const v of ["", "0", "-1", "Infinity", "1e6", "0.000000001"])
      assert.throws(() => profile({ ...form, [k]: v }, names));
  for (const fields of [
    { minutes: "1.1" },
    { tp1: "51" },
    { cap: "1000000001" },
    { max_active: "7" },
    { risk: "101" },
    { leverage: "0.5" },
  ])
    assert.throws(() => profile({ ...form, ...fields }, names));
  assert.throws(() => profile(form, []));
});
test("active plans hide on outage, suspension, stale network, expiry and config change", () => {
  const body = sample();
  assert.equal(currentRows(body, at).length, 1);
  for (const change of [
    { connection: "stale" },
    { ready: false },
    { configured: false },
    { as_of: at - 15000 },
    { time: at - 20000 },
    { config_version: "other" },
  ])
    assert.deepEqual(currentRows({ ...body, ...change }, at), []);
  for (const state of [
    "已过期",
    "已失效",
    "监控暂停",
    "事件顺序不确定",
    "触及止损",
    "触及TP3",
  ]) {
    const row = { ...body.active[0], state };
    assert.deepEqual(currentRows({ ...body, active: [row] }, at), []);
    assert.throws(() => copyText(row, at));
  }
  assert.deepEqual(currentRows(body, at + 60000), []);
  assert.throws(() => copyText(body.active[0], at + 60000));
  assert.deepEqual(currentRows(undefined, at), []);
});
test("detail and clipboard match current snapshot, including warnings", () => {
  const row = sample().active[0];
  assert.equal(sections(row).length, 10);
  for (const value of [
    "BTC/USDT",
    "等待入场",
    "做多",
    "100 – 102",
    "合成条件",
    "止损 96",
    "TP1  110",
    "TP2  115",
    "TP3  120",
    "净盈亏比",
    "6.1",
    "到期",
    "不保证成交",
  ])
    assert.ok(copyText(row, at).includes(value));
  for (const bad of [
    { side: -1 },
    { symbol: "other" },
    { algorithm: "old" },
    { warnings: [] },
    { plan: { ...row.snapshot.plan, stop: "NaN" } },
    { plan: { ...row.snapshot.plan, targets: ["110", "102", "130"] } },
  ])
    assert.equal(
      validRecord({ ...row, snapshot: { ...row.snapshot, ...bad } }),
      false,
    );
});
test("rapid switching, delayed analysis or revised candle drops plan overlay", () => {
  const rows = currentRows(sample(), at);
  assert.deepEqual(
    lines(rows, "15m", "v1", "0.3.0", "old").prices,
    [100, 102, 96, 110, 115, 120, 98, 99, 122],
  );
  for (const args of [
    ["1h", "v1", "0.3.0", "old"],
    ["15m", "v2", "0.3.0", "old"],
    ["15m", "v1", "0.3.0", "new"],
    ["15m", "v1", "0.2.0", "old"],
  ])
    assert.equal(lines(rows, ...args), null);
  assert.equal(lines([], "15m", "v1", "0.3.0", "old"), null);
});

test("corrupted risk, versions and score cannot be displayed or copied", () => {
  for (const mutate of [
    (t) => { t.risk.quantity = "1.0001"; },
    (t) => { t.risk.outcomes[1].quantity = "0.30001"; },
    (t) => { t.risk.shares = [80, 21, -1]; },
    (t) => { t.risk.utilization = "1.1"; },
    (t) => { t.risk.combined = "NaN"; },
    (t) => { t.risk.fee_pct = true; },
    (t) => { t.plan.stop = ["96"]; },
    (t) => { t.risk_version = "old"; },
    (t) => { t.market_time = t.signal - 1; },
    (t) => { t.score.total = 100; },
    (t) => { t.score.parts[0].points = -1; },
    (t) => { t.evidence["5m"].indicators.adx = null; },
    (t) => { delete t.versions["4h"]; },
    (t) => { delete t.risk; },
  ]) {
    const body = sample();
    const row = body.active[0];
    mutate(row.snapshot);
    assert.equal(validRecord(row), false);
    assert.deepEqual(currentRows(body, at), []);
    assert.throws(() => copyText(row, at));
  }
  assert.equal(validRecord(null), false);
  assert.throws(() => profile(form, [names[0], names[0]]));
  const body = sample();
  body.active[0].updated = at + 1;
  assert.deepEqual(currentRows(body, at), []);
  assert.throws(() => copyText(body.active[0], NaN));
});

test("candidates disappear on expiry, pause or stale observation", () => {
  const item = {
    name: names[0], confirmed: false, side: 1, expires: at + 1000, evidence: "测试",
  };
  const body = { ...sample(), candidates: [item] };
  assert.deepEqual(currentCandidates(body, at), [item]);
  assert.deepEqual(currentCandidates(body, at + 1000), []);
  for (const patch of [
    { configured: false }, { ready: false }, { as_of: at - 20000 },
    { connection: "recovering" }, { time: at + 2000 },
    { candidates: [{ ...item, confirmed: "false" }] },
  ]) assert.deepEqual(currentCandidates({ ...body, ...patch }, at), []);
});

test("invalidated plan loses overlay and copy even with matching original versions", () => {
  const body = sample();
  const row = currentRows(body, at)[0];
  const draw = (rows) => lines(rows, "15m", "v1", "0.3.0", "old");
  assert.equal(draw([row]).id, row.snapshot.id);
  const history = { ...row, state: "已失效", updated: at + 1000 };
  const fresh = { ...body, time: history.updated, active: [history] };
  assert.equal(validRecord(history), true);
  assert.deepEqual(currentRows(fresh, history.updated), []);
  assert.equal(draw([history]), null);
  assert.equal(draw(currentRows({ ...fresh, active: [] }, history.updated)), null);
  assert.throws(() => copyText(history, history.updated), /计划不可用/);
});
