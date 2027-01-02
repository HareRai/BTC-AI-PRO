# Early full-parser check of initial WS frames (2026-12-24)

## Why this is not a handset diagnosis

The previous Android combined preview `d429df0` was rejected during frame replay; the exact raw device frame remains unavailable. The prior diagnostic and native timing improvements (`104ef38`, `0f07e0c`) do not establish its cause. The user authorized continued development research and was told not to repeatedly install or tap.

A single bounded real public cloud-host **WS-only** probe used the existing nine public BTC-USDT subscriptions, no account, no REST, no retry. It stopped at a connection timeout after 10.009 seconds, received zero frames and did not publish. This is not evidence of a handset or exchange outage. The raw-empty file's digest and summary are recorded separately. Two retained morning public captures were rechecked locally without touching the exchange; their accepted quote/heartbeat statistics are summarized separately and are historical, not current quotes. No new live REST or paid service was used.

## Remaining avoidable REST work

Even after the timing gate is repaired, native ACK/Ping readiness alone does not validate all already received raw messages with the authoritative Python collector. Before this change, a malformed JSON/business response, unconfirmed topic, invalid trade, OHLC or clock error **already in the initial prefix** could start the full 19-request pair/metadata collection and then be rejected by final replay. The previous native timing fix does not address that separate scenario. This explains why an initial parser check can avoid quota waste; it does not predict today's remaining failure rate.

## Design

`check_live_prefix` uses the exact same bounded frame/time/ordering/parser code as the complete replay, with a separate positive result `prefix_ok=true, ready=false, publish=false`. It requires all nine ACKs and an actual timely Ping, but intentionally does not assert full history, quote, risk or strategy readiness. The immutable native initial snapshot is passed through the existing asset-only WebView and its already loaded Python runtime using bounded ordered data chunks; no new JS bridge, network connection, REST request, account or model call is introduced. The native sampler is created only after a matching, timely prefix result and the still-current native timing gate. No more than six seconds may be spent waiting for that local result, within the existing overall 95-second deadline. Missing chunks, stale evidence, superseded/invalid session, parser error and local timeout stop the attempt before REST. A new capture is never automatically retried.

The original final replay is still mandatory: it revalidates every raw frame including later frames, eight independently confirmed REST pairs, all three risk inputs, exact 10-second quote freshness and policy state. The added gate can refuse an already invalid initial prefix; a positive prefix is not a quote, a strategy, a successful full acquisition or a publication permission. No strategy/risk or cost thresholds are relaxed.

## Validation

- Targeted tests replayed all 15 earlier invalid-frame cases through the prefix gate, with the identical bounded diagnostic and no arbitrary raw-text disclosure. Positive ACK/Ping-only prefix remains explicitly not ready, missing Ping and expired heartbeat are blocked, missing later risk input/invalid later frame still fails the full replay. Existing full results, including timing and final quote, retain their previous outcomes.
- The actual bundled browser/Pyodide test passed positive, corrupt frame, wrong run, cancellation, missing chunk and expired prefix; full replay and both risk workers still passed. Browser is a controlled test, not Android hardware.
- Previously saved public capture prefixes contain 113 and 141 frames (~25.5 and 32.2 kB). Independent CPython host measurements over 30 runs P50 2.056 and 2.497 ms, maximum 2.927 and 6.636 ms respectively. Both prefixes pass; complete original outputs exactly match the previous summaries (one blocked on close rollover, one historical admission passed). These measured host times are not mobile latency or a guarantee of live success.
- TypeScript check, 87 original Android tests, 0 failed/skipped. Initial static test intentionally retained its no-WebSocket-in-pane assertion; the new UI status was reworded to avoid falsely matching the prohibited class name. Actual native compile/full CI for the new commit are separately required.

No new APK, real strategy, real OpenAI call, paid service or real trade. The earlier phone failure remains unresolved until there is direct evidence; the preflight avoids needlessly reading bars for an already-invalid initial prefix.
