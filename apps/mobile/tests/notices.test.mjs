import { test } from "node:test";
import assert from "node:assert/strict";
import {
  checkStatus,
  clock,
  checkedInt,
  freshNotices,
  parseClock,
  requestId,
  route,
} from "../src/notices.ts";
const m = {
  id: 2,
  title: "合成测试",
  category: "strategy",
  target: "a".repeat(64),
  sent: 1000,
  expires: 70000,
  level: 2,
  score: 81,
};
const preferences = {
  enabled: true,
  strategy: true,
  signal: true,
  system: true,
  risk: true,
  price: true,
  local: false,
  sound: false,
  vibration: false,
  critical: true,
  minimum: 0,
  score: 81,
};
const x = {
  preferences,
  time: 1000,
  unread: 1,
  tasks: {},
  config: {},
  freshness: "live",
  recent: [m, m],
};
test("foreground deduplication, expiry, switches and scoring", () => {
  const known = new Set();
  assert.deepEqual(freshNotices(checkStatus(x), known, 2000), [m]);
  assert.deepEqual(freshNotices(x, known, 2100), []);
  for (const change of [
    { enabled: false },
    { strategy: false },
    { score: 82 },
    { minimum: 3 },
  ])
    assert.deepEqual(
      freshNotices(
        { ...x, preferences: { ...preferences, ...change } },
        new Set(),
        2000,
      ),
      [],
    );
  assert.deepEqual(freshNotices(x, new Set(), 80000), []);
  assert.throws(() => checkStatus({ ...x, recent: [{}] }));
});
test("only typed, unexpired notification destinations", () => {
  assert.equal(route(m, 4000).page, "ticket");
  assert.equal(
    route({ ...m, target: "https://invalid.example" }, 2000),
    undefined,
  );
  assert.equal(route(m, 70000), undefined);
  assert.equal(
    route({ ...m, category: "system", target: "10" }, 1000).page,
    "risk",
  );
  assert.equal(
    route({ ...m, category: "price", target: "a".repeat(32) }, 1000).page,
    "hits",
  );
});
test("time, numeric bounds and operation identifiers", () => {
  assert.equal(clock(parseClock("23:50")), "23:50");
  assert.throws(() => parseClock("24:30"));
  assert.throws(() => checkedInt("2.3", 2, 8));
  assert.equal(checkedInt("8", 2, 8), 8);
  assert.match(requestId(), /^[a-f0-9]{32}$/);
});
