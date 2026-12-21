import { test } from "node:test";
import assert from "node:assert/strict";
import {
  checkStatus,
  clock,
  checkedInt,
  freshNotices,
  canInterrupt,
  inQuietHours,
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
  start: 0,
  end: 0,
  zone: 'UTC',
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

test("quiet boundaries, configured IANA zone, daylight saving and fail-closed config", () => {
  const p = { ...preferences, start: 22 * 60, end: 6 * 60 };
  const at = (time) => Date.parse(time);
  for (const [t, quiet] of [
    ["2026-12-21T21:59:59Z", false],
    ["2026-12-21T22:00:00Z", true],
    ["2026-12-22T00:00:00Z", true],
    ["2026-12-22T05:59:59Z", true],
    ["2026-12-22T06:00:00Z", false],
  ]) assert.equal(inQuietHours(p, at(t)), quiet);
  assert.equal(inQuietHours({ ...p, zone: "Asia/Tokyo" }, at("2026-12-21T13:00:00Z")), true);
  const daytime = { ...p, zone: "America/New_York", start: 60, end: 120 };
  assert.equal(inQuietHours(daytime, at("2026-11-01T05:30:00Z")), true);
  assert.equal(inQuietHours(daytime, at("2026-11-01T06:30:00Z")), true);
  assert.equal(inQuietHours(daytime, at("2026-11-01T07:00:00Z")), false);
  assert.equal(inQuietHours({ ...p, start: 0, end: 0 }, 0), false);
  assert.equal(inQuietHours({ ...p, zone: "bad-zone" }, 0), true);
  assert.equal(inQuietHours({ ...p, start: -1 }, 0), true);
});

test("server-sent ordinary notification consumed at quiet boundary; inbox unchanged", () => {
  const time = Date.parse("2026-12-21T22:00:05Z");
  const row = { ...m, category: "price", sent: time - 10000, expires: time + 60000 };
  const p = { ...preferences, start: 1320, end: 360 };
  const snapshot = { ...x, preferences: p, time, recent: [row] };
  const known = new Set();
  assert.deepEqual(freshNotices(snapshot, known, time), []);
  assert.deepEqual(snapshot.recent, [row]);
  assert.deepEqual(freshNotices({ ...snapshot, preferences }, known, time + 2), []);
  assert.equal(canInterrupt({ ...row, level: 4 }, p, time), true);
  assert.equal(canInterrupt({ ...row, level: 4 }, { ...p, critical: false }, time), false);
  assert.equal(canInterrupt({ ...row, level: 4 }, { ...p, enabled: false }, time), false);
  assert.equal(canInterrupt({ ...row, level: 4 }, { ...p, price: false }, time), false);
});
