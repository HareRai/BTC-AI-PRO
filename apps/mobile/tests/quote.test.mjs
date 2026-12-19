import test from "node:test";
import assert from "node:assert/strict";
import { endpoint, exchange, parse, fresh } from "../src/quote.ts";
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
