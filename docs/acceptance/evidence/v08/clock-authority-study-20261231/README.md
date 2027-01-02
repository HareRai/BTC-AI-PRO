# 2026-12-31 — repeated Android clock rejection and proposed bounded time reference

**Status: offline research only. No authorized runtime time reference,
no change to admission, no actual real-time acceptance, no publication.**

## Exact latest evidence

- Commit `a4e8662618038fd22e8c7be8fcf717f9c2a38933`,
  [Android run 52970092104](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52970092104).
- Actual APK, actual offline 16/16 and disposable-signer upgrade passed.
  Real Wi-Fi preflight passed, 19 REST attempts completed, 569 frames at
  terminal close. The immutable input frozen earlier contains 559 frames,
  611 trades. The extra bounded 3-second future observation was actually
  attempted, failed. Strict Android and independent bundled WASM both
  denied `MARKET_QUOTE_FUTURE`; no first snapshot, no recovery, no strategy.
- Original [artifact 18332089887](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52970092104/artifacts/18332089887).
  ZIP SHA256 `2781c8bca672890c27a04503b8cc38f2032bb3edfa099ee739368f82eb8f3c46`;
  independently downloaded, ZIP verified and private Library checkpoint
  saved. The evidence file SHA256 is recorded in result.json.
- 611 real trades lead their guest local receipt by 568..622ms
  (median 620ms). Latest trade T exceeds raw frozen wall by 411ms.
  Host/guest ADB observation intersections, guest minus host:
  pre-sync [-725,-706]ms, before [-725,-706]ms, after [-727,-695]ms.
  Host chrony reported synchronized PHC0 stratum 1 and 4ns slow,
  not proof of external absolute UTC or continuous guest offset.
- Android automatic time set to enabled, network refresh command actually
  returned true with a fresh network time sample. System detector reports
  device wall update threshold 2000ms and no automatic wall correction.
  Guest/host relative disagreement remained. Network sample estimated
  uncertainty 2ms, age 90347ms at freeze. Projected over the archive's
  recorded elapsed coordinates, it differs from device raw wall by
  725..726ms. It is an **unauthenticated SNTP estimate**, not a trusted
  authority nor a proven UTC bound.
- Latest core 52970100528, AI 52970100717 and runtime lab 52970092138
  succeeded. The existing workflow auto-triggered old zero-interruption
  host soak 52970092083 and it failed; this does not erase the separately
  approved safe-reconnect pass 52787141445. No manual repeat requested.

## Reproducible, explicitly conditional feasibility study

`analyze-a4e8662.py` is located in acceptance documentation, not included in
the APK, runtime, worker, tests that grant eligibility, or online workflow.
It replays the original input unchanged first, checks its rejection, and
derives a host-relative sample hull from the actual pre/post ADB observations.
The hull [695,727]ms is not a bound across the full capture. IF it had
enclosed the actual offset throughout, all recorded trade receipts would
precede neither endpoint's current time and all the original closed-bar
boundaries would agree. Both transient endpoint views of the same original
public exchange payloads reach the original parser's initial accepted state,
with ready=false and publish=false. All exchange raw payloads, Kline rows,
end coordinates and original file are unchanged. This is **not** a measured
valid time reference, correction, passing actual test, strategy or reason to
apply 695..727ms to a different test or phone. Result always declares
continuous_clock_bound_established=false and
authenticated_time_reference_established=false.

Reproduce inside repository root with the independently downloaded artifact
extracted to an evidence directory and the identical pure bundled source:

```bash
p=$(mktemp -d)
python tools/android-runtime-lab/pack.py backend "$p/base.json"
python tools/runtime-risk-proof/prepare_live.py backend "$p/base.json" "$p/live.json"
python tools/runtime-risk-proof/prepare_inputs.py backend "$p/live.json" "$p/risk.json"
python - "$p/risk.json" "$p/pure" <<'PY'
import json, pathlib, sys
for name, code in json.load(open(sys.argv[1])).items():
    path = pathlib.Path(sys.argv[2])/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code)
PY
PYTHONPATH="$p/pure:tools/runtime-risk-proof" python \
 docs/acceptance/evidence/v08/clock-authority-study-20261231/analyze-a4e8662.py \
 /actual/extracted/upgrade-evidence
```

## Proposed next architecture (requires explicit authorization before runtime changes)

The present local wall rule remains mandatory unless a new independent,
bounded source is established. Ordinary OS wall synchronization alone is
not enough. Android documentation explicitly says the network-time clock
may use insecure protocols and accuracy is not guaranteed. BingX publishes
a public HTTPS server-time endpoint, but a successful authenticated TLS
request is not by itself proof of its timestamp accuracy, generation time,
or synchronization with every WS/REST node. Existing reference_clock.py
is a nonpublishing, bounded *historical* conditional replay; it must not be
suddenly treated as a continuous runtime authority.

1. **Independent evidence first.** In a separately labelled nonpublishing
   actual Android reference experiment, collect fresh, exact authenticated
   BingX HTTPS time replies, actual native wall/monotonic send and receive,
   short observation groups (existing maximum 5/three short minimum),
   exact endpoint and no-cache/no-redirect validation, and Android OS
   independent network-time samples solely to reject conflict. No price,
   WS event timestamp, Kline, or mark timestamp may calibrate its own
   validator. Record verified endpoint semantics, raw samples, uncertainty,
   clock continuity, origin and actual failure. Android SNTP or host
   offset can never be the sole source. If a trustworthy time bound cannot
   be established, no strategy; a new source/service needs separate
   user consent. No added credentials or paid services.
2. **Conservative interval, never a constant correction.** Let
   [L(m), U(m)] be independently verified bounds on actual time at native
   monotonic coordinate m. Do not overwrite raw device/WS/REST timestamps
   or set system clock. Enclose request latency, quantization and validated
   drift, obtain overlapping fresh references with bounded lifetime. The
   earlier experimental 300ms interval-width constraint is not a market
   skew tolerance. On missing samples, stale reference, wide interval,
   contradictory reference, clock jump, synchronization discontinuity,
   session generation change or device sleep/resume without proof, revoke
   all current evidence and fail closed. No adjustment derived from a
   denied trade or learned historical offset.
3. **Preserve the exact market/strategy security bounds.** A trade T must
   satisfy T <= L and U-T <= the original freshness limit, also preserve
   all original raw receipt ordering, heartbeat and session controls.
   Two endpoints must select the same closed boundaries for every requested
   timeframe and agree on all original strict gate outcomes. Reject
   if a boundary or funding settlement straddles the interval. Preserve the
   entire original two-phase strategy, risk and exact native watermark;
   both endpoint decisions must be independently equivalent before allowing
   even a private candidate. Compute and verify only original strategy
   logic, never choose signals or an endpoint to create a pass. No
   executable strategy without the original independent validation and
   journal/lifecycle requirements.
4. **Budget and availability are not safety exceptions.** Keep 95s initial,
   2s handoff, 8s two-phase and original per-request duration, dual
   wall/monotonic pacing, 19-market-REST max per 95s, rolling cap,
   cooldown and rate-limit guards. Reference requests must share the
   original public pacing/quota accounting, not be a covert additional
   burst. Schedule with the actual sample ledger; never widen the 95s
   admission or bypass a denied refresh to fit. If a reference renewal
   competes with simultaneous 8-cycle market reads, withhold and record
   the interruption. No fabricated missed-minute decision, no retry for
   an uncertain time reference to seek an agreeable sample. Test
   quota/scheduling feasibility before proposing activation.
5. **Acceptance.** Test raw future-by-1ms at the lower bound, equality,
   upper-bound stale-by-1ms, 1m/1w boundary and funding straddles, server
   disagreement, spoofed/stale sources, clock jump/reboot/lifecycle,
   buffered quote/native acknowledgement race, simultaneous 8-cycle
   close, rate limit and automatic reconnect. Preserve prior failures,
   complete independent exact replay of real reference and rolling
   inputs, actual Android successful live decisions plus network-loss
   withdrawal/recovery, full regression and approved 120-minute safe
   long test. True physical phone and actual original signer remain
   required separately; never call mock acceptance or temporary
   signer an available upgrade. No merge, production or release authorization.

References (official):
- https://developer.android.com/reference/android/os/SystemClock#currentNetworkTimeClock()
- https://source.android.com/docs/core/connect/time/network-time-detection
- https://developers.bingx.com/
- https://github.com/BingX-API/api-ai-skills/blob/main/skills/swap-market/api-reference.md
