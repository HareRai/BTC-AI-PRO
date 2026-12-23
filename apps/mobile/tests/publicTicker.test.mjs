import test from "node:test";
import assert from "node:assert/strict";
import { gzipSync, gunzipSync } from "node:zlib";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import ts from "typescript";
import * as quote from "../src/quote.ts";

const exports = {};
runInNewContext(
  ts.transpileModule(readFileSync(new URL("../src/publicMarketSocket.ts", import.meta.url), "utf8"), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  }).outputText,
  { exports, require: () => quote, ArrayBuffer, Uint8Array,
    setTimeout: (...args) => globalThis.setTimeout(...args),
    clearTimeout: (...args) => globalThis.clearTimeout(...args) },
);
const { openPublicPrice, parsePublicTick, publicPriceSocketUrl, publicPriceTopic } = exports;

const time = 1_800_000_000_000;
const tick = (time, price = "48501.1") => JSON.stringify({
  dataType: publicPriceTopic, data: { e: "lastPriceUpdate", s: "BTC-USDT", E: time, c: price },
});

test("public latest trade uses E, rejects stale, future, wrong symbol, wrong topic and invalid prices", () => {
  assert.deepEqual({ ...parsePublicTick(tick(time), time) }, { price: "48501.1", time });
  for (const value of [tick(time - 15001), tick(time + 5001), tick(time, "0"), tick(time, "-100"),
    tick(time, "NaN"), tick(time).replace('"E":', '"T":'), tick(time).replace('"s":"BTC-USDT"', '"s":"ETH-USDT"'),
    tick(time).replace("@lastPrice", "@markPrice"), "bad json", "x".repeat(8193)])
    assert.equal(parsePublicTick(value, time), undefined);
});

test("compressed heartbeat and quote, ordering, reconnect, and cancelled old channel", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const notices = [], sends = [], sockets = [];
  const close = openPublicPrice((bytes) => gunzipSync(Buffer.from(bytes)).toString(), x => notices.push(x), url => {
    assert.equal(url, publicPriceSocketUrl);
    const socket = { binaryType: "", send: (msg) => sends.push(msg), close() { this.closed = true; } };
    sockets.push(socket);
    return socket;
  }, () => time);
  try {
    const a = sockets[0];
    a.onopen();
    assert.equal(JSON.parse(sends[0]).dataType, publicPriceTopic);
    assert.equal(a.binaryType, "arraybuffer");
    const bin = (s) => Uint8Array.from(gzipSync(s)).buffer;
    a.onmessage({ data: bin("Ping") });
    assert.equal(sends[1], "Pong");
    a.onmessage({ data: bin(tick(time)) });
    assert.equal(notices.at(-1).tick.price, "48501.1");
    a.onmessage({ data: tick(time - 1, "7") });
    assert.equal(notices.at(-1).tick.price, "48501.1");
    const obsolete = a.onmessage;
    t.mock.timers.tick(8000);
    assert.equal(a.closed, true);
    assert.equal(notices.at(-1).status, "rest");
    t.mock.timers.tick(2000);
    assert.equal(sockets.length, 2);
    obsolete({ data: tick(time + 1, "800") });
    assert.equal(notices.at(-1).status, "connecting");
    close();
    assert.equal(sockets[1].closed, true);
    t.mock.timers.tick(60000);
    assert.equal(sockets.length, 2);
  } finally { close(); }
});
