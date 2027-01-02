# Foreground live frame validation diagnostics (2026-12-24)

## Device observation and limits of evidence

The combined test APK at `d429df04248480c06a1bdfabb336d1e5c9a1161c` produced a user-reported terminal receipt at 18:42:20 JST: “实时准入未通过：实时连接内存在无效消息或超时”. This is a blocked historical acquisition, not a strategy decision or an assertion that any specific frame was incorrect. No raw device recording was available to distinguish acknowledgement timeout, heartbeat timeout, malformed response, invalid trade timestamp, candle regression or another parser error. The user's screenshot is retained privately; no personal data is published.

The wording originates in `check_live_recording`, where `Observation.feed` previously collapsed all caught validation and timing failures into a Boolean. A native frozen capture had reached Python validation, but the Python replay stopped before its final REST/risk/quote gate. This does **not** prove all of those later checks passed. No new phone retry or live network probe was initiated.

## Targeted diagnosis, not relaxed admission

The same original collector parser and exact 20-second acknowledgement, 25-second heartbeat, existing frame-size and strategy quote-age predicates are preserved. The failure path still closes the session and clears all evidence, with no automatic retry, additional REST request, changed timestamp or publication. The replay now includes the failing frame ordinal and a fixed, allowlisted reason; raw payloads, arbitrary exception strings and credentials do not enter the receipt. A newly opened session clears the diagnostic. Native network controls, strategy, risk, budget and journal rules remain unchanged.

## Tests

- `live_replay_check.py`: 39 results comprising original valid/invalid tests, 15 independent diagnostic mutations and session-reset assertion; all simulated. The new mutations distinguish delayed acknowledgement and heartbeat, bad JSON/business status, unconfirmed/duplicate acknowledgement, malformed and out-of-window trade data, missing fields, invalid number, K-line boundary/OHLC and volume regression. The expected error label and frame ordinal are verified; untrusted text is not echoed.
- `live_check.py`: 42 existing transport checks passed. A positive control and all previous safety blocks remain unchanged.
- Historical public recording rechecks (not new live test): original 09:26 JST capture with archive SHA256 `fed95077e91f3a6065db776056e1cea300dd29211dd86879860ce458206522bc` still blocks on 1m close rollover; original 09:27 JST capture with SHA256 `82a060d3909f5ffe0f9723e0175de925996523c51e77db1fc080ebb877fe22d2` still passes historical admission with nine confirmed subscriptions, eight periods, 1461 frames and three risk inputs. Exact output compared against prior summaries, not current prices or a published strategy.
- Browser/WebAssembly test adds a malformed frame and verifies exact bounded receipt text, no raw message leakage and no publication. Actual Android receipt in a revised APK is not yet verified. No new preview is built in this diagnostic-only change.

No new expenses, real model calls, trade access or orders.

Local verification commands: regenerated pure source via `pack.py` and `prepare_live.py`; ran `live_check.py`, `live_replay_check.py`, and the two historical recording replays against this isolated source. `LAB_CHROME=/tmp/chromium bash apps/mobile/scripts/verify-local-analysis.sh` completed successfully, including bundled browser detailed receipt, both workers and native-shaped replay. `npm run check` and `npm test` passed (87/87, zero failed/skipped). Full PR checks are rerun for the actual review commit.
