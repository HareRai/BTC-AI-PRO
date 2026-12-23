import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { normalizeWatchPrice, shortWatchDurations } from "../src/shortWatchInput.ts";
import { exchange } from "../src/quote.ts";

const load = path => readFileSync(new URL(path, import.meta.url), "utf-8");
const base = "../modules/btc-short-watch/android/src/main";
const code = name => load(base + "/java/expo/modules/btcshortwatch/" + name + ".kt");

test("price input preserves decimal precision and refuses invalid values", () => {
  assert.equal(normalizeWatchPrice(" 65123.123456789012 "), "65123.123456789012");
  for (const bad of ["", "0", "-1", "1e8", "Infinity", "65,000", "1.1234567890123"])
    assert.equal(normalizeWatchPrice(bad), null);
  assert.deepEqual(shortWatchDurations, [30, 60, 120]);
});

test("native feature uses the same public-only endpoint and has no broadcast receiver", () => {
  const feed = code("BingxQuote");
  assert.ok(feed.includes(JSON.stringify(exchange)));
  assert.match(feed, /instanceFollowRedirects = false/);
  const manifest = load(base + "/AndroidManifest.xml");
  assert.match(manifest, /android:exported="false"/);
  assert.match(manifest, /android:foregroundServiceType="dataSync"/);
  assert.match(manifest, /android:stopWithTask="true"/);
  assert.doesNotMatch(manifest, /<receiver|BOOT_COMPLETED|REQUEST_IGNORE_BATTERY_OPTIMIZATIONS/);
  assert.match(code("ShortWatchService"), /START_NOT_STICKY/);
});

test("release settings exposes local monitoring without changing the backend mode", () => {
  const settings = load("../src/view.tsx");
  const panel = load("../src/ShortWatchPanel.tsx");
  assert.match(settings, /<ShortWatchPanel\s*\/>/);
  assert.match(settings, /保存服务地址/);
  assert.match(panel, /未开启通知，暂不开始/);
  assert.doesNotMatch(panel, /storeOrigin|Authorization|backendBase/);
});
