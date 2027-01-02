#!/usr/bin/env bash
set -euo pipefail
repo="$(git rev-parse --show-toplevel)"
lab="$repo/tools/android-runtime-lab"
out="$(realpath -m "${1:?output directory required}")"
: "${ANDROID_HOME:?Android SDK required}"
sdk="$(find "$ANDROID_HOME/build-tools" -name aapt2 -type f | sort -V | tail -1)"
sdk="$(dirname "${sdk:?Android build tools required}")"
androidJar="$(find "$ANDROID_HOME/platforms" -name android.jar -type f | sort -V | tail -1)"
test -f "$androidJar"
tmp="$(mktemp -d)"
server_pid=
cleanup() {
  if [[ -n "$server_pid" ]]; then kill "$server_pid" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
mkdir -p "$tmp/assets" "$tmp/classes" "$tmp/dex" "$out"
find "$lab/assets" -maxdepth 1 -type f -exec cp -t "$tmp/assets/" {} +
python3 "$lab/pack.py" "$repo/backend" "$tmp/assets/source-subset.json"
node "$lab/prepare-ticker.mjs" "$repo/apps/mobile/src" "$tmp/assets"
python3 - "$tmp/assets/source-subset.json" "$tmp/pure" <<'PYTHON'
import json
import sys
from pathlib import Path
root = Path(sys.argv[2])
for name, content in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).items():
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
PYTHON
bash "$lab/verify-closed-pair.sh" | tee "$out/closed-pair-check.txt"
PYTHONPATH="$tmp/pure:$lab/assets" python3 "$lab/closed-feed-check.py" | tee "$out/closed-feed-check.txt"

npm pack --ignore-scripts --registry=https://registry.npmjs.org --pack-destination "$tmp" pyodide@314.0.8
blob="$tmp/pyodide-314.0.8.tgz"
expected='74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ=='
actual="$(openssl dgst -sha512 -binary "$blob" | openssl base64 -A)"
test "$actual" = "$expected"
for name in pyodide.js pyodide.asm.mjs pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do
  tar -xOf "$blob" "package/$name" > "$tmp/assets/$name"
  test -s "$tmp/assets/$name"
done
tar -xOf "$blob" package/README.md > "$out/pyodide-readme.md"
if [[ "${LAB_BROWSER_CHECK:-0}" == 1 ]]; then
  python3 -m http.server --bind 127.0.0.1 --directory "$tmp/assets" 48874 >"$out/browser-server.log" 2>&1 &
  server_pid=$!
  sleep 1
  node "$lab/browser-check.mjs" http://127.0.0.1:48874/ | tee "$out/browser-check.txt"
  kill "$server_pid"
  server_pid=
fi
javac --release 8 -cp "$androidJar" -d "$tmp/classes" "$lab/java/com/btcaipro/runtimelab/MainActivity.java" "$repo/apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/ClosedBarReader.java" "$repo/apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/ClosedPairPolicy.java" "$repo/apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/HistoricalReadPacer.java" "$repo/apps/mobile/modules/btc-local-analysis/android/src/main/java/expo/modules/btclocalanalysis/RollingRequestPacer.java"
mapfile -t class_files < <(find "$tmp/classes" -name '*.class' -print)
"$sdk/d8" --min-api 24 --lib "$androidJar" --output "$tmp/dex" "${class_files[@]}"
"$sdk/aapt2" link -I "$androidJar" --manifest "$lab/AndroidManifest.xml" -A "$tmp/assets" -o "$tmp/unsigned.apk"
zip -qj "$tmp/unsigned.apk" "$tmp/dex/classes.dex"
"$sdk/zipalign" -f 4 "$tmp/unsigned.apk" "$tmp/aligned.apk"
LAB_KEY_PASS="$(openssl rand -hex 24)"
export LAB_KEY_PASS
if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::add-mask::$LAB_KEY_PASS"; fi
keytool -genkeypair -keyalg RSA -keysize 3072 -validity 60 -alias preview -keystore "$tmp/lab.p12" -storetype PKCS12 -storepass:env LAB_KEY_PASS -keypass:env LAB_KEY_PASS -dname 'CN=BTC AI Pro isolated runtime lab'
apk="$out/BTC-AI-Pro-trade-quote-lab.apk"
"$sdk/apksigner" sign --ks "$tmp/lab.p12" --ks-key-alias preview --ks-pass env:LAB_KEY_PASS --key-pass env:LAB_KEY_PASS --out "$apk" "$tmp/aligned.apk"
"$sdk/apksigner" verify --verbose --print-certs "$apk" >"$out/apk-info.txt"
"$sdk/aapt" dump badging "$apk" >>"$out/apk-info.txt"
grep -F "package: name='com.btcaipro.tradequotelab'" "$out/apk-info.txt"
unzip -t "$apk" >/dev/null
unzip -Z1 "$apk" >"$tmp/contents"
grep -Fxq assets/pyodide.asm.wasm "$tmp/contents"
grep -Fxq classes.dex "$tmp/contents"
if grep -Eq '^lib/|\.(p12|pem|keystore)$' "$tmp/contents"; then exit 1; fi
git rev-parse HEAD > "$out/commit.txt"
stat -c '%s bytes' "$apk" >>"$out/apk-info.txt"
(cd "$out"; sha256sum BTC-AI-Pro-trade-quote-lab.apk > SHA256SUMS)
