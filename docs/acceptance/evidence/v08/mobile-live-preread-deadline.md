# Native live-read deadline parity (2026-12-24)

## Evidence and scope

The combined preview `d429df0` failed on the device at 18:42:20 JST with the original generic WebSocket-frame receipt. Actual raw device frames are unavailable; the precise cause is still unknown. Diagnostic-only change `104ef38` identifies specific rejected frames. Subsequent source inspection identified a separate demonstrable mismatch, not a diagnosis of that handset failure.

Before this change, the native collector marked reads ready after nine ACKs and any Ping, while the pane waited up to 25 seconds from the acquisition start. Independent replay rejects an ACK while still connecting more than 20 seconds after actual socket open, and rejects any processed frame when the previous Ping (or socket open before first Ping) is over 25 seconds old. A Ping at +10s followed by the ninth ACK at +21s can therefore authorize a native REST read even though replay cannot pass the session. This can waste public REST quota. These are existing project bounds, not a claim about official exchange timing.

## Correction

`LiveReadGate` tracks actual socket-open wall/monotonic clocks and receipt timestamps. It checks before accepting a frame and before native REST reads. A permanently expired deadline or clock anomaly invalidates the socket; native close discards the capture. ACK and first Ping deadlines remain distinct (timely ACK at +20s and first Ping at +25s pass the pure timing gate); the existing overall startup timeout and 95s collection deadline are not extended. A later frame, ACK or Ping cannot resurrect an invalidated session. Each REST pair and metadata call reuses the existing paced sampler with the same active predicate, checked before and after pacing and after a response. A read already in flight is not claimed to be cancellable; its incomplete pair is discarded, and a known expired session cannot begin a subsequent read. The original replay parser, strict 10s quote gate, strategy/risk, journal, REST pacing, cooldown and quota controls are unchanged. No live strategy publication is enabled.

## Verification

`bash tools/android-runtime-lab/verify-closed-pair.sh` passed, including the new `LiveReadGateCheck` against the **actual** `ClosedPairPolicy` using a deterministic fake clock. Late ninth ACK and late first/recurring heartbeat lead to zero bar and risk-metadata calls; expiration during paced pair reads blocks the second request and discards the first page. Inclusive timing limits, a timely later first Ping, renewed heartbeat, clock shift and socket-open-relative timing also pass. No real network or account was used.

All data in the new timing test are simulated. It demonstrates prevention of wasted requests on a proven timing failure, not proof that the earlier device error has been resolved. No new APK is built solely for this change.

Integrated local checks also passed: `LAB_CHROME=/tmp/chromium bash apps/mobile/scripts/verify-local-analysis.sh` (native preread policy, 39 replay results, bundled browser and workers); `npm run check` and `npm test` (87/87, no failed or skipped). Android native compilation and full exact-head CI are checked separately in GitHub Actions. No new charge or real OpenAI call.
