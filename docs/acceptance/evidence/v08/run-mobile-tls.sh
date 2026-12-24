#!/usr/bin/env bash
# Loopback-only integration with an explicitly synthetic ticker. Not a production deploy.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
tmp=$(mktemp -d)
pid=
proxy_pid=
trap 'if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; fi; if [ -n "$proxy_pid" ]; then kill "$proxy_pid" 2>/dev/null || true; fi; rm -rf -- "$tmp"' EXIT
chmod 700 "$tmp"
cd "$tmp"
cat > fixture.py <<'PY'
from app.main import Feed, Ticker, create_app, now

class SyntheticFeed(Feed):
    def snapshot(self):
        at = now()
        return Ticker(symbol="BTC-USDT", source="BingX", price="98765.4321", time=at, received=at)

app = create_app(SyntheticFeed())
PY
openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 1 -subj '/CN=Phase8 disposable test CA' -keyout ca.key -out ca.crt >/dev/null 2>&1
openssl req -newkey rsa:2048 -sha256 -nodes -subj '/CN=localhost' -keyout web.key -out web.csr >/dev/null 2>&1
printf 'subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n' > web.ext
openssl x509 -req -in web.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 1 -sha256 -extfile web.ext -out web.crt >/dev/null 2>&1
cat > verify.mjs <<'JS'
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { runInNewContext } from "node:vm";
import assert from "node:assert/strict";

const mobile = process.env.MOBILE;
const origin = "https://127.0.0.1:18817";
const ts = createRequire(mobile + "/package.json")("typescript");
const quote = await import(pathToFileURL(mobile + "/src/quote.ts").href);
function load(name) {
  const code = ts.transpileModule(readFileSync(mobile + "/src/" + name + ".ts", "utf8"), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  }).outputText;
  const exports = {};
  runInNewContext(code, {
    exports, require: () => quote, fetch, AbortController, setTimeout, clearTimeout, WebSocket, Error,
  });
  return exports;
}
const { probeBackend } = load("connection");
const { marketSocket } = load("marketSocket");
if (process.argv.includes("untrusted")) {
  await assert.rejects(probeBackend(origin, new AbortController().signal), /HTTPS/);
  console.log("Untrusted TLS certificate rejected by mobile public probe");
} else {
  const result = await probeBackend(origin, new AbortController().signal);
  assert.equal(result.tick.price, "98765.4321");
  assert.match(result.version, /^0\.7\.0$|^1\.0\.0-rc\.1$/);
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      stop();
      reject(new Error("Fixture WSS never reached live state"));
    }, 7000);
    const stop = marketSocket(origin, ({ status, tick }) => {
      if (status !== "live") return;
      clearTimeout(timer);
      stop();
      try {
        assert.equal(tick.price, result.tick.price);
        resolve();
      } catch (error) {
        reject(error);
      }
    });
  });
  console.log("FastAPI fixture + verified TLS transport + app HTTPS probe and WSS decoder returned the same synthetic quote");
}
JS
export PYTHONPATH="$root/backend:$tmp"
export MOBILE="$root/apps/mobile"
if [[ -n "${CADDY:-}" ]]; then
  export XDG_CONFIG_HOME="$tmp/caddy-config" XDG_DATA_HOME="$tmp/caddy-data"
  export BTC_TLS_HOST=127.0.0.1:18817 BTC_TLS_BIND=127.0.0.1
  export BTC_TLS_CERT_FILE="$tmp/web.crt" BTC_TLS_KEY_FILE="$tmp/web.key"
  "${PYTHON:-python}" -m uvicorn fixture:app --host 127.0.0.1 --port 8000 --ws websockets > server.log 2>&1 &
  pid=$!
  "$CADDY" validate --config "$root/deploy/Caddyfile.example" --adapter caddyfile > proxy-check.log 2>&1 || { cat proxy-check.log; exit 1; }
  "$CADDY" run --config "$root/deploy/Caddyfile.example" --adapter caddyfile > proxy.log 2>&1 &
  proxy_pid=$!
else
  "${PYTHON:-python}" -m uvicorn fixture:app --host 127.0.0.1 --port 18817 --ssl-keyfile web.key --ssl-certfile web.crt --ws websockets > server.log 2>&1 &
  pid=$!
fi
ready=0
for i in $(seq 1 20); do
  if curl -fsS --noproxy '*' --cacert ca.crt https://127.0.0.1:18817/health >/dev/null 2>&1; then ready=1; break; fi
  sleep .5
done
if [ "$ready" != 1 ]; then cat server.log; exit 1; fi
env -u NODE_EXTRA_CA_CERTS node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types verify.mjs untrusted
NODE_EXTRA_CA_CERTS="$tmp/ca.crt" node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --experimental-strip-types verify.mjs trusted

if [[ -n "${CADDY:-}" ]]; then
  code=$(curl -sS --noproxy '*' --cacert ca.crt -o /dev/null -w '%{http_code}' https://127.0.0.1:18817/docs)
  [ "$code" = 404 ]
  printf '%16385s' 'phase-8 synthetic body' > too-large.txt
  code=$(curl -sS --noproxy '*' --cacert ca.crt -o /dev/null -w '%{http_code}' --data-binary @too-large.txt https://127.0.0.1:18817/api/v1/market/ticker)
  [ "$code" = 413 ]
  printf 'Caddy config validates; service docs blocked (404); excessive body blocked (413)
'
fi
