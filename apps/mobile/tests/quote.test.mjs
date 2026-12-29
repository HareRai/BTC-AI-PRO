import test from "node:test";
import assert from "node:assert/strict";
import { endpoint, exchange, parse, fresh, DirectQuoteGate } from "../src/quote.ts";
// Synthetic fixtures only. No production fallback.
const now = 1700000000000;
const data = { symbol: "BTC-USDT", price: "100.00", time: now };
test("direct and backend contracts", () => {
  assert.equal(parse({ code: 0, data }, true, now).price, data.price);
  assert.equal(parse({ ...data, source: "BingX" }, false, now).time, now);
  assert.throws(() => parse(data, false, now));
});
test("fail closed", () => {
  for (const patch of [
    { price: 0 },
    { price: NaN },
    { price: null },
    { symbol: "BTC-USD" },
    { time: now + 5001 },
    { time: now - 15001 },
  ])
    assert.throws(() =>
      parse({ code: 0, data: { ...data, ...patch } }, true, now),
    );
  for (const body of [null, { code: 0, data: null }, { code: 100410, data }])
    assert.throws(() => parse(body, true, now));
  assert.equal(fresh(now, now + 15001), false);
});
test("public origin only", () => {
  assert.equal(endpoint(""), exchange);
  assert.equal(
    endpoint("https://a.example/"),
    "https://a.example/api/v1/market/ticker",
  );
  for (const url of ["http://a", "https://a@b", "https://a/?key=bad"])
    assert.throws(() => endpoint(url));
});

test("preserve high precision strings and reject malformed values", () => {
  for (const price of ["", "0.0", "-1", "2e3", "123,456", true, [1], " 1 "]) {
    assert.throws(() =>
      parse({ code: 0, data: { ...data, price } }, true, now),
    );
  }
  assert.equal(
    parse({ code: 0, data: { ...data, price: "1234.567890123456" } }, true, now)
      .price,
    "1234.567890123456",
  );
  assert.equal(fresh(now, now + 15000), true);
  assert.equal(fresh(now + 5001, now), false);
});

test("shared direct quote gate denies older WS and keeps REST enabled, even after UI expiry", () => {
  const gate = new DirectQuoteGate();
  const rest = { price: "100", time: now };
  assert.equal(gate.observe(rest, "REST", now, 0), true);
  // Distinct, individually fresh WS updates older than the accepted REST quote
  // cannot prolong push freshness or roll back the visible price.
  for (const elapsed of [1, 1000, 5000, 7999]) {
    assert.equal(gate.observe({ price: "99", time: now - 1 }, "WSS", now + elapsed, elapsed), false);
    assert.equal(gate.freshPublic(now + elapsed, elapsed), false);
  }
  assert.equal(gate.observe({ price: "101", time: now + 9000 }, "REST", now + 9000, 9000), true);
  assert.equal(gate.freshPublic(now + 9000, 9000), false);
  // Last accepted tick has expired; old frames still cannot advance the gate.
  assert.equal(gate.observe(rest, "WSS", now + 25000, 25000), false);
  assert.equal(gate.observe({ price: "102", time: now + 25000 }, "WSS", now + 25000, 25000), true);
});

test("live push receipt is tied to admitted quote, clocks and foreground instance", () => {
  const g = new DirectQuoteGate();
  const first = { price: "100", time: now };
  assert.equal(g.observe(first, "WSS", now, 100), true);
  assert.equal(g.observe(first, "WSS", now + 1, 101), false);
  assert.equal(g.freshPublic(now + 7999, 8099), true);
  assert.equal(g.freshPublic(now + 8000, 8100), false);
  assert.equal(g.freshPublic(now - 1, 101), false);
  assert.equal(g.freshPublic(now + 1, 99), false);
  assert.equal(g.freshPublic(now + 1, 8100), false);
  // A REST response racing a fresh push does not switch sources.
  assert.equal(g.observe({ price: "101", time: now + 1 }, "REST", now + 1, 101), false);
  assert.equal(g.observe({ price: "99", time: now }, "WSS", now + 1, 101), false);
  assert.equal(g.disconnect(), true);
  assert.equal(g.freshPublic(now + 1, 101), false);
  assert.equal(g.disconnect(), false);
  assert.equal(g.observe({ price: "101", time: now + 1 }, "REST", now + 1, 101), true);
  assert.equal(g.observe({ price: "100", time: now }, "WSS", now + 2, 102), false);
  // Foreground restart has independent state; source freshness still applies.
  const resumed = new DirectQuoteGate();
  assert.equal(resumed.freshPublic(now + 2, 102), false);
  assert.equal(resumed.observe({ price: "100", time: now + 5003 }, "WSS", now + 2, 102), false);
  assert.equal(resumed.observe({ price: "100", time: now - 14999 }, "REST", now + 2, 102), false);
  assert.equal(resumed.observe(first, "REST", now + 2, 102), true);
});


test("display expiry during wall-clock correction never admits an older individually fresh quote", () => {
  const gate = new DirectQuoteGate();
  assert.equal(gate.observe({ price: "100", time: now + 4000 }, "REST", now, 100), true);
  assert.equal(fresh(now + 4000, now - 2000), false);
  assert.equal(fresh(now - 2000, now - 2000), true);
  assert.equal(gate.observe({ price: "99", time: now - 2000 }, "WSS", now - 2000, 101), false);
  assert.equal(gate.freshPublic(now - 2000, 101), false);
  // This receipt is near the existing absolute 15-second display expiry:
  // local 8-second push watch must not keep REST suppressed beyond it.
  const other = new DirectQuoteGate();
  assert.equal(other.observe({ price: "101", time: now - 14999 }, "WSS", now, 0), true);
  assert.equal(other.freshPublic(now + 1, 1), true);
  assert.equal(other.freshPublic(now + 2, 2), false);
});
