# Rolling Android integration, candidate v17 (not release)

The Android native controller now only marks a minute evaluated after an actual completed
second decision and an exact current native ACK. Incomplete computation can retry within
the same current minute; no missing minute is replayed. No cooldown, public quota, timeout,
freshness, historical verification or original risk parameter was relaxed.

The actual bundled Python worker projects a bounded, non-executable current-minute
explanation from the original completed decision: eight period directions, six family
structural/risk statuses, whitelisted reason and two timestamps only. Native validates the
schema/current evidence, then the WebView renders it; native invalidation, missing readiness,
minute boundary, page loss, cancellation and new session clear it. The original journal
positive-candidate rehearsal still rolls back and the executable publication toggle remains
closed. No price/size/ticket or real funds are exposed. Recovery display records monotonic
time from socket invalidation to next completed verified decision and missing complete
minutes between those decisions; it is not an uninterrupted service claim.

## Already verified locally
- Replayed the recorded first actual decision against the original analysis: gate
  `关键周期冲突`, 8 directions [0,0,0,1,1,0,-1,-1], all six family statuses blocked,
  unchanged original withheld result.
- Real bridge source, synthetic transport: 19 checks passed, including native ACK handoff,
  current session, bounded schema, expired receipt and incomplete-decision rejection.
- Native policy/controller suite passed locally. Genuine online 120-minute safety evidence
  is separate, recorded in [dual-safe-soak-20261231.md](dual-safe-soak-20261231.md).

## Candidate verification (not yet run at writing)
The dedicated workflow performs package build, original mobile regressions, bundled actual
WASM, byte-for-byte asset verification, offline actual Android v16→v17 same-disposable-signer
upgrade, theme preference retention, actual WebView synthetic safety tests, then genuine
BingX Android online two current minute snapshots, real OS network interruption, revocation
and bounded fresh recovery. Each test must pass; failed steps remain failures. Synthetic
test inputs are explicitly not online evidence. No evidence of a user phone result.

## Signature blocking delivery
User-delivered v16 APK SHA256
`50d95ef6317524c819a6a54ae5bcce1fca0d53f48661f9a7d5ef08af675ce904`,
package `com.btcaipro.app.previewhistory`; certificate SHA256
`8c156aaa867ab014b2dd6f310109244bfd0fccf1d9e352dc5be0409b5bfc2311`.
No matching private signing key recovered in current task workspace. GitHub's verified
v16 payload used a different disposable certificate. Re-signing its exact unchanged
non-signature ZIP contents under a new disposable CI key only proves update mechanics,
not compatibility with the user's v16 installation. Candidate CI APK is NOT a user
delivery. Never instruct uninstall or claim user upgrade until actual certificate and
upgrade retention are verified. No release, main merge, trading or added service fees.

### First candidate CI and targeted correction

Run [52813960655](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52813960655)
at e48266b: actual bundled WASM rolling proof and 19 bridge checks passed;
full mobile test stopped at explicit reference diagnostic isolation contract because
the new rolling declaration was placed before its existing source boundary.
This is an actual failed build gate, not APK success. Moved the new helpers
after the existing rolling marker (no behavioral or test expectation change).
Local 26/26 mobile contracts and 19/19 bridge checks pass after correction.
New workflow will repeat all build gates before actual emulator tests.


### Second candidate gate failure (880dedc5)

Run [52814351555](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52814351555)
and PR checks [52814364587](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52814364587)
confirmed the prior reference-isolation fix and all bundled runtime verification;
the original runtime lab, backend and deterministic AI checks passed. Both
mobile suites stopped on the same interaction fixture, `local-risk-draft.test.mjs`,
which used the old exact UI label "选择已保存方案（仅影子核验）" and expected
the old warning. No APK built, no device evidence yet. Updated test to exercise
the current independent analysis label and explicit no-executable-ticket,
no-account-access, local-only confirmation. Assert the reference draft remains
unset before confirmation and invalidate a pending confirmation on leaving the
screen. The production lifecycle, original risk gates, and release prohibition
are unchanged. Trigger the full build gates on this exact correction.


### Third candidate: real WebView revocation failure and minimal correction

[Run 52824704567](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52824704567)
at 0f191a4: full mobile tests, bundled WASM, APK build and temporary-signer
offline emulator upgrade passed (same UID, firstInstallTime, retained dark
theme, one launcher). Core CI 52824712182 and AI CI 52824712184 passed.
Actual Android WebView then failed at `actual_webview_gate_revokes` after
rendering a synthetic bounded summary. Online Android verification did not
run. Preserve [original device artifact 18273155577](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52824704567/artifacts/18273155577)
SHA256 7814b5e0cf6ee98b9cedc981af1fc61f3aeb32f98f446aa4a205cb3b519995c9
(verified ZIP; already in Library). The built disposable APK is not for user
delivery; the actual user's signing key remains unverified.

Root cause: classic script global function `clearRollingAnalysis` was
overwritten by the same-named Window bridge callback. Internal calls with the
session object then silently did not clear the UI. The previous VM mock used
a separate window object, masking the real browser failure. A minimal local
Node VM reproduction with Window=globalThis demonstrates stale text before
and clearing after renaming the internal function. Rename it to
`resetRollingAnalysis` while retaining the native external bridge name;
exercise the shared global in the existing bridge test and add explicit
checking/incomplete/waiting, wrong/current generation clear and end-run
checks. No market, strategy, risk, time or quota changes. Full bridge suite
and actual Android offline/online gates must rerun; the isolated reproduction
does not constitute device acceptance. Do not repeat the passed 120-minute
worker soak or distribute a mismatched signer.


### Fourth candidate: online Android initial acquisition failure (795fa3c)

[Run 52878419775](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52878419775)
at 795fa3c: actual APK build and manifest `com.btcaipro.app.previewhistory`,
version 17 / 1.0.0-rc.10 passed. All core, AI, isolated lab, mobile and bundled
WASM CI passed. Full x86_64 emulator temporary same-signer v16→17 upgrade
preserved UID, firstInstallTime and dark-theme preference; exactly one launcher.
The real Android WebView revocation regression now passed 10 checks.
The **online Android test nevertheless failed** before the first verified
minute snapshot: `contracts · 读取已取消`. No two distinct decisions,
deliberate network-interruption recovery, or actual user-phone result was
established. No publication. Independent artifact 18294643009 was downloaded
and verified against SHA256
`f9ef0a641edd1b39633c917a5817f4b1c81c5b7da8318c23302494fca35f6fd8`;
archive `phase8-rolling-device-failure-795fa3c.zip` preserved in Library.
The exact user's original certificate is still not established for any v17.

The old device log captured only the last 500 lines; the app's initial
socket close lacked a typed first-cause receipt. A generic CANCELLED can
mean native buffer rejection, actual wire failure, expired initial budget,
or another terminal event. We do **not** infer a BingX defect from this.
There is also observed default-network activity during the emulator's
radio start, but the actual first-close cause cannot be established.

Targeted diagnostic correction:
- Retain the first native close reason (fixed codes, wall/monotonic age,
  phase, frame and ACK counts, original gate reason, bounded buffer reject
  type/pre-clear counts and existing wire-recovery eligibility). Later cleanup
  cannot overwrite it. Preserve exactly the existing close/retry decisions,
  strict 95s initial deadline, 4096 frames, 8MiB, 1MiB/frame, 500ms monotonic
  consistency, 3500ms pacing, original gates, and risk parameters.
- Display that receipt with terminal/cancelled rolling acquisition; log only
  bounded public read names and actual successful REST timing coordinates,
  attempted/completed counts and existing retry cause. No private settings,
  key, risk profile, ticket or raw response body is added to logs.
- Real emulator verifies first-close receipt immutability offline and records
  native termination and driver status/default-network transitions through
  online acceptance. Before the first click only, require 10s stable,
  validated Android default network after test radio enable (no analysis
  request/timeout extension). Deliberate OS disruption still occurs only
  after two genuine minute decisions. A terminal acquisition fails immediately;
  no hidden restart, no synthetic substitute and no changed acceptance.
- Local original native/replay checks and 18 new exact-limit diagnostic
  checks passed; 26/26 retained static mobile contracts passed. These are
  offline regression checks, not online restoration. Rerun the actual APK
  and emulator gates to establish the precise first cause or successful
  acquisition/recovery.



### Fifth candidate: actual dual-clock request pacing defect (b92aa9b)

[Run 52884087822](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52884087822)
built the APK; temporary signer offline upgrade and actual WebView
revocation passed (12 checks), as did mobile/bundled WASM/core/AI/lab CI.
Actual Android online acceptance failed before its first verified decision.
The independently downloaded [original device artifact 18296209754](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52884087822/artifacts/18296209754)
SHA256 `71c4c2c50afd87c23db5a02fe1a6478103c3c5ec9583c7f1018b1ba8b2136d2d`
is preserved as `phase8-rolling-device-failure-b92aa9b.zip` in Library.
The validated default Wi-Fi network remained 102, all 19 REST reads
completed and the eight periods were collected. The owner closed in the
initial phase at age 72,218 ms, 506 raw frames, ACK 1/1, with no native
buffer or gate rejection. This is not evidence of a wire interruption.
The generic owner exception obscured the exact failing worker reason.

A deterministic violation is visible in the original raw public receipt
coordinates (not reconstructed market data):

| Read | wall requested | monotonic requested |
|---|---:|---:|
| contracts | 1798684257405 | 251946 |
| premiumIndex | 1798684260904 | 255446 |
| difference | **3499** | **3500** |

The independent Python `ContinuousObservation._read` and native
`RollingRestBudget.accept` require **both** gaps >= 3500ms. The sampler
only paces its own earlier monotonic reservation; the actual HTTP readers
sampled later clock coordinates. Thus these actual receipt values cannot
pass the unchanged independent gate, irrespective of whether another gate
also failed. No raw market rows were present in this artifact, so we do
not claim to have reproduced the entire live recording or proved there
were no other causes.

Targeted fix: retain the original sampler and add a shared serial
`RollingRequestPacer` at the actual request coordinate inside both public
HTTP readers, across initial acquisition and subsequent same-session
rolling refresh. Wait for both measured gaps and strict prior response
ordering; preserve original actual timestamps verbatim, original deadline,
all quota checks, boundary checks, same-source receipts, response limits,
500ms consistency and independent worker/native validators. No new retry,
synthetic data, endpoint or parameter. The existing independent history
and one-shot readers remain on their original path. The exact same
instance crosses the verified initial handoff, not a reset clock.
A narrowly allowlisted initial worker first-cause receipt records pacing,
clock, admission or protocol rejection without exporting private profile,
payload or market values. Unknown, wrong-serial and publication-bearing
failure messages remain rejected.

Local pure native suite passed including 19-read reproduction,
3500/3499 correction, subsequent refresh, deadline/response/cancel/drift
and duplicate rejection; 26/26 static mobile contracts, 22/22 bridge
checks and 154/154 bundled-source pure Python protocol/strategy cases
passed. These are synthetic regression evidence only. Actual bundled
WASM additional typed-denial test and full APK/device pipeline must pass
in CI. No real Android sustained decision/recovery result, no original
user signature, no user APK delivery. Prior 120-minute host safety pass
is preserved without claiming Android or zero-interruption acceptance.


### Sixth candidate: pre-acquisition emulator network race and Java 8 lab (2d11e9f)

[Android run 52907838822](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52907838822)
passed mobile checks, bundled WASM verification, APK build, disposable signer
v16->v17 upgrade (same UID and first install time, dark preference, one launcher),
and actual offline Android WebView 12 checks. Core 52907843771 and AI
52907843689 also passed. Its online stage nevertheless failed **before market
acquisition**, at the instrumentation assertion `actual_network_state`.
The raw shell dump reported default cellular network 101 already validated,
but the app-UID ConnectivityManager returned no default at instrumentation
startup. The previous instantaneous assertion ran before activity launch and
before the original 40s/10s validated stable-window preflight. The evidence
does not show whether or when a new app-UID network became available, and no
BingX REST/WS admission request or strategy snapshot was reached. The dual-clock
request fix is therefore still unverified against a completed actual online run.
[Device artifact 18306979496](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52907838822/artifacts/18306979496)
independently downloaded and ZIP-tested, SHA256
`70915ad9cfbf45c4d86afa2e7ffef929d370908b94c4448d73a5327e0a29d5e8`,
saved as `phase8-rolling-device-failure-2d11e9f.zip` in Library.

Separately [standalone lab run 52907838804](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52907838804)
failed compiling the shared ClosedBarReader at --release 8 because the previous
new boundary guard used a Java switch expression; the explicit Java 8 file
list also lacked the new RollingRequestPacer. Preserve the guard's exact
periods/boundary and all pacing/validation; change its implementation to the
Java 8-compatible switch statement plus identical floorDiv offset formula;
include the narrow pacing dependency in the standalone compile list rather
than pulling in the rolling controller.

Test-only preflight fix: offline retains strict immediate no-default
assertion and guest firewall checks. Online traces initial app-UID network
without claiming readiness. The existing 40s preflight now actually runs and
requires the same real validated default-network identity and transport for
10 consecutive seconds of observations, resetting on loss/change/validation
failure, backwards time, or a sample gap >1s. Immediately before the explicit
native click recheck the actual app-UID default again on the UI thread; if it
changed, stay within the same original preflight, with no analysis click or
request. No online result can be accepted until the actual two distinct
minute snapshots, actual OS network loss, revocation, original bounded
reconnection and fresh validated snapshot all pass. No widened 95s acquisition,
strategy, risk, rate or reconnect gate. Network preflight is instrumentation
only, not a substitute for market admission. Preserve shell default-network
timeline and exact app-UID observations.

Local retained pure native suite and 17 new named startup-window checks plus
consecutive-sampling cases passed. The local slim JRE compiler exercised
Java 8 syntax/class target (-source 8 -target 8); full --release 8 Android lab
build requires the actual CI SDK. Static mobile and bridge regressions passed
26/26 and 22/22. No real online Android acceptance or actual-user signer yet;
no APK for user delivery. The already validated host safety test remains
distinct from the unfinished device test.

### Seventh candidate: first independent strict gate rejection (7828ff7)

[Actual Android run 52911283984](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52911283984)
passed APK compilation, disposable upgrade, offline WebView (12/12), and the
actual validated network preflight. On the first online acquisition, 19/19
public REST reads finished; eight independent closed-bar pairs were requested
and both measured inter-request clock gaps met the existing 3500ms minimum.
The app logged 430 frames, ACK 1/1, no buffer or native gate error, acquisition
age 73055ms, and `rolling_worker_failure mode=rolling_start serial=1
reason=INITIAL_STRICT_GATE`. Native wire eligibility was false. OWNER_CLOSE
followed that failure as owner cleanup, not proof of an exchange-initiated
disconnect. No first validated real snapshot and no strategy publication.
[Raw artifact 18309356236](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52911283984/artifacts/18309356236)
was independently downloaded, checked and ZIP-tested (SHA256
`71d41947e0ac48d16d3663757180b6ec5a18ccf62c8f8b5a1c1b7f6939a38a7a`).
The preflight and pacing defect did not recur in this recording. However,
the previous receipt collapsed several strict rejection paths and the archive
lacks the exact public REST bodies/WS frames passed to the independent Worker.
It cannot yet prove which inner condition denied admission.

Next candidate therefore preserves the first fixed rejection category from the
actual pair validator and inspection stages through the bundled Worker,
WebView and native terminal receipt. It distinguishes explicit period/pair
failures, market consistency/freshness, public risk input and configuration
failures; unknown or malformed categories do not become valid receipts. No
change to acceptance thresholds, check order, market inputs, strategy,
risk controls, budgets or reconnect rules. Owner cleanup remains fail-closed.

Add an instrumentation-APK-only observer forwarding the original initial
Worker message unchanged, retaining the exact public packet and eight
period pairs from the most recent initial request, excluding the synthetic
reference profile and any private user input. Serialize/export only after a
test verdict; the observer is explicitly excluded from the candidate APK.
Archive the exact public evidence and SHA256; separately replay it with the
same bundled WASM and existing explicit instrumentation reference profile.
A successful online CI verdict still requires two different real minute
snapshots, actual OS network loss, revocation, fresh recovery after the
original cooldown and fresh independent admission; now it additionally
requires independent initial replay. Denied real input remains denied and the
run fails. If no initial message reached the Worker, a blank recording is
not accepted as evidence. This is initial-admission evidence, not a complete
continuous recording.

Local bundled-source continuous protocol/strategy regressions 157/157,
static mobile 26/26, bridge 23/23, dual and original replay/native regression
suites and test-only observer fixture passed. These are not device-online
evidence. Actual bundled WASM and Android build/replay still require CI;
the exact inner market failure is not yet established or fixed. No claim of
actual Android sustained strategy recovery, original signer continuity or
user APK delivery. The separate authorized host controlled-reconnect long test
remains a 7200.176s safety pass with 370.424s recorded interruption, not an
uninterrupted or Android pass.

### Seventh candidate result and independent journal hardening

[Android run 52929772957](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52929772957)
at `3e44a10182fd38bc61f3518191066f90eda7ca37` **passed actual x86_64
Android emulator online (13 checks)**, offline WebView (12 checks), and
independent actual initial public input replay. Original artifact
[18316915306](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52929772957/artifacts/18316915306)
SHA256 `08afd3b868cb3d09bb07bc9c7c25ef58a3366631e87e059852d4ddc1f9e66789`
is already saved in Library; independently materialized, SHA verified against
GitHub digest and ZIP integrity verified. The captured initial packet (last
recovered session, 382 frames) SHA256
`0b6cc7950c55b11eab6c23f6f0d811494f8334cfda8be24ad896639940ae500d`
matches the original receipt; bundled WASM replay accepted it with
`ready=false, publish=false` pending the independent current checkpoint.

Raw device timeline (UTC, add 9h for JST): actual first and second distinct
minute snapshots at 08:31:34.067 and 08:32:12.766; actual OS network fault
elapsed 233223ms, socket closed as WIRE_SOCKET; old snapshot revoked at
08:32:13.177, no snapshot during offline interval; radios restored elapsed
243668ms, fresh independently admitted snapshot elapsed 606213ms
(08:38:25.756). Test fault-to-recovery 372.990s, UI reports 372s (truncated)
and 5 full unreviewed minutes. Explicit stop revoked. All 3 snapshots were
withheld due to key-period conflict, not executable strategies. This does
not prove a positive candidate nor actual-phone or Android 120-minute
completion. Prior failed run is preserved. Core 52929780485, AI 52929780508
and isolated runtime lab 52929772915 succeeded. Disposable upgrade retained
UID 10209, first install timestamp and dark preference; actual user signer
unverified. No APK for user delivery. Prior host long safety pass remains
separate; no zero-outage claim.

Subsequent candidate strengthens the native rolling private transaction,
with exact original independent decision/quote/pinned local-risk limits and
current acknowledged batch/time/deadline checks both outside and **inside**
the existing SQLite transaction: after lock acquisition, after aggregate
risk and duplicate calculation, after ticket insert, after event insert,
after rollback and after close. A lost current receipt returns STALE,
not completed WITHHELD; it clears the candidate summary and leaves the
minute eligible for the original in-minute retry. A current actual cumulative
risk denial stays WITHHELD. Positive real candidates remain rollback only.
No changes to strategies, thresholds, REST/WS, time budget or reconnect
eligibility. The one-shot legacy rehearsal retains its original behavior.

Extend existing native storage self-test in its isolated synthetic DB with
6 stale rollback coordinates and 5 stale isolated commit coordinates,
including between the atomic row writes, rejection at cumulative risk
assessment, positive current rollback, fresh isolated commit and unchanged
restart/duplicate/expiry/integrity checks. No real publication entry point
is enabled. Actual offline emulator must run the self-test through the real
native button, verify its result and isolated cleanup, with named log
evidence preserved before the online log clear. This is a synthetic
transaction/atomicity proof, not proof of a durable real publication permit
or full live lifecycle. Final real commit/display, original lifecycle
continuity on reconnect, and actual signer are not yet complete.

Local updated mobile static contract: 26/26 passed; retained pure native
rolling and original independent replay/fresh-recovery/history suites passed.
Actual Android
SQLite, build, offline firewall and fresh online recovery require the new
CI run. No production deployment or expense.

### Eighth candidate: exact future quote denial (f710be7)

[Actual Android run 52946041913](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52946041913)
built successfully, retained the disposable upgrade and passed all 16 offline
WebView/native checks including the six rolling rollback and five isolated
atomic-write checkpoints, native button and isolated DB cleanup. Online
initial admission failed; no first real snapshot or strategy publication.
The recorded independent bundled WASM replay also denied the 405-frame input
as MARKET_STALE. 19/19 REST reads finished; terminal native OWNER_CLOSE
recorded 411 frames, ACK1/1, age 72671ms, no native buffer/gate error.
Original [artifact 18322378163](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52946041913/artifacts/18322378163)
SHA256 `bd9583b15553805609e668b7d61206f674a13a4d4d978c65df3886932025f0f7`,
independently downloaded, hash and ZIP verified, archived in Library
`phase8-rolling-device-failure-f710be7.zip` (do not duplicate).

Exact public packet: start wall 1798713118773, start elapsed 131328,
freeze wall 1798713190310, elapsed 202865; latest trade T 1798713190651
is 341ms **in the future relative to the real frozen local wall**.
Last Ping age 1504ms; final independent 1m second REST receipt age 3003ms.
All 392 trade rows have T minus their actual frame receipt wall between
501 and 518ms (median 516ms); no interval during the last three seconds
permitted the latest recorded T to become non-future before the next frame.
By contrast the prior passing recovered packet had 370 trades, lead
-339 to -318ms (median -320ms). This proves the strict denial, not why
exchange and guest clock disagree; neither raw trade T nor host wall is an
independent exchange clock calibration. No deletion, reordering, offset
adjustment, earlier-quote substitution or future-data allowance.

New diagnostic distinguishes the original dual stale gate's future quote,
old quote and stale heartbeat without altering readiness. Replaying the
exact original failed and passed inputs locally against the bundled-source
extraction gives MARKET_QUOTE_FUTURE and accepted initial respectively.
The new dual initial scheduling retains the first original three-second
capture window; only when the native latest timestamp is still ahead within
the original parser range at that window's expiry may it use **one additional
at most three-second same-session capture opportunity**. This changes the
substage scheduling, not the hard 95-second total, and reserves the original
15-second Worker handoff; no new REST, reconnect, budget reset, cross-close
or changed quote freshness. Wake at the real hint timestamp if nearer than
the original polling slice. All WS frames still reach fresh independent
replay and actual wall/elapsed must strictly pass. No hint grants admission.
If the lead persists, stay denied; the historical/non-dual path has no
additional wait. Add five host/guest wall round-trip brackets before and
after the CI online test, diagnostic only, never adjusting clocks or
authorizing strategy. Persistent clock lead remains an unresolved actual
availability risk; this scheduling change cannot guarantee that a valid
window exists.

Local: actual immutable failure and success raw Python replays (not WASM),
23 native freshness assertions (including exact rejection coordinates),
full retained native and dual synthetic regressions, 26/26 mobile static,
23/23 bridge passed. New bundled WASM typed future-denial test added.
Actual APK, offline native self-test and real online recovery CI still
required. No real strategy publication or original-user signing proof.

### Ninth candidate: pre-installation emulator ADB transport failure (485cd91)

[Android run 52949817172](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52949817172)
at `485cd91673916a9542677db0b22de730d78b4a5c` passed bundled WASM/local
analysis verification, full mobile check/test, audit, Expo dependencies and
actual v17 APK compilation/disposable signer build. Independent runtime lab
52949817078, core 52949823446 and AI 52949823385 all passed.
The device stage failed before installing either APK or applying the
offline firewall, at 11:01:20.480 UTC: `adb: unable to connect for root:
closed`, job 163936415534 step 14. Original emulator log has "Boot
completed in 39892 ms", followed by shutdown/trap and an offline ADB
warning. It does not prove whether adbd would subsequently have recovered,
nor the root UID, app network, actual market or clock status. No new offline
WebView, device upgrade, initial real quote, strategy or recovery result.
No conclusion about the preceding future-quote fix can be drawn.

[Artifact 18323524538](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52949817172/artifacts/18323524538)
SHA256 `af45208703daaa75a9412de9d9446824373b97485a2f2592714fadb883fd05eb`
already saved as `phase8-rolling-device-failure-485cd91.zip` in Library;
independently downloaded from the saved copy, SHA verified against GitHub,
ZIP tested. Contains only four emulator/startup files, no market recording.
Do not duplicate the archive.

Infrastructure-only next candidate: explicitly launch the disposable
emulator on port 5554; every adb command and the existing upgrade verifier
inherit the exact serial. Preserve the original 180s initial transport
wait, then bounded 270s stable boot and 90s root stage. Require three
consecutive observations of a live PID, device transport, actual emulator
property, boot completion, shell UID and package service; root must have
three actual UID=0 observations. A root request returning closed or timing
out does not imply success or necessarily permanent failure; inspect the
same real transport afterwards, with at most two root requests and no
emulator replacement. Explicit unsupported root or exhaustion fails closed.
Record actual transport/shell/root responses with remaining budget and
early-failure logcat; never set a guest clock or advance to firewall with
unverified root. This is pre-installation CI plumbing only; the original
offline firewall, no-default-network evidence, upgrade, 16 offline checks,
13 online checks, original market capture/risk/timing/strategy and independent
replay remain unchanged. No recovery of a failed market test by this helper.

Local 10/10 synthetic startup state-machine checks passed, including
exact closed response, reconnect with real UID observation, closed without
root transition (bounded second request), false successful root response,
non-emulator, absent package service, dead PID, unsupported root and deadline.
Workflow YAML parse and actual extracted shell syntax validated. Real emulator
startup, offline and online still require CI. No formal release or user APK.


### 201de9b actual Android initial admission rejection (21:13 JST)

Run [52959051799](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52959051799)
built the APK and passed all 16 offline checks. Actual online reached 450
frames, 19/19 REST attempts, ACK 1/1; initial native/Worker admission rejected
MARKET_QUOTE_FUTURE, independent replay confirmed rejection, no snapshot,
strategy publication or recovery test. The recorded first 444 frames contain
439 trades, every trade T minus guest wall receive 650–685 ms (median 683 ms).
The frozen latest quote was 622 ms ahead of guest wall; the additional
bounded 3-second observation was actually attempted and did not solve it.
Five before/after host/guest observations respectively intersect at
[-799,-783] ms and [-799,-778] ms for guest minus host; host wall/monotonic
drift during individual brackets was only microseconds. This is evidence of
relative clock disagreement, not independent verified UTC on either host or
exchange, and not a safe offset for the strategy gate.

Raw [artifact 18329061801](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52959051799/artifacts/18329061801),
ZIP SHA256 93d5a6bfdb814d1cd05d9cf6a3c17d538ccb92f3ad5463f644f7766d4c4a936a,
independently downloaded and verified. No claim of stable live strategy.

Next candidate changes CI only. After offline proof and real default network
return, before online instrumentation, record host NTP/chrony status, guest
clock brackets, existing automatic-time setting, network time and time
detector state. If ordinary OS automatic time is already enabled and Android
reports its supported command, issue one bounded stock network-time refresh
(no manual date, clock offset, changed settings, injected suggestion,
alternate NTP server, or market-derived time); record service responses and
fresh brackets. AOSP may reject small corrections or fail to reach SNTP.
Refresh success is not proof of a clock correction or authenticated UTC.
The 40-second diagnostic budget runs before the unchanged first 95-second
market gate, with no market requests or retries. Unavailable reference is
recorded, never simulated or used for allowance. The actual online and
independent replay gates are unchanged and must independently succeed.
The reference can diagnose CI, not authorize a strategy or prove real
handset clock integrity. Changing the runtime admission clock source would
require separate validated evidence and approval.

Android OS references:
https://source.android.com/docs/core/connect/time/network-time-detection
https://android.googlesource.com/platform/frameworks/base/+/2b65ebc34025a3791c88fe25d6ef068f32da46b4/services/core/java/com/android/server/NetworkTimeUpdateServiceShellCommand.java

Saved verified original ZIP in Library. Local six synthetic command-boundary
checks passed (enabled/disabled/unavailable/false/timeout and non-emulator
target), Python compile and extracted workflow shell syntax passed. These
are not actual UTC proof, emulator synchronization or market acceptance.


### cbf1e03 initial admission passed; minute decision not completed (21:43 JST)

Run [52963361380](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52963361380)
built the actual APK, passed offline WebView 16/16, and the unchanged
strict initial replay: accepted=true, ready=false, publish=false,
next_frame=captured_frames=394. The actual Android entered the rolling
controller at device 12:38:59.126 UTC and intermittently displayed admitted
(six sampled transitions 12:40:51–12:41:44) followed by checking. The
original 240-second first snapshot assertion failed; no completed displayed
minute, no tested OS loss/recovery, no publication. The raw artifact contains
only the initial public inputs, not later rolling packets, so we cannot
attribute each rolling denial to a single cause or assert that no first/second
calculation was attempted.

Independent raw analysis: all 380 trade frames in the initial packet have
trade T minus guest receive wall 205..259 ms, median 254 ms; the newest
T exactly equals the frozen wall (not a future quote at initial freeze).
Between consecutive trade receipts the local non-future time windows (upper
bound before order/heartbeat/other admission gates) totaled 3852 ms over
68039 ms, 53 positive windows, 13 at least 100 ms, longest 239 ms.
This demonstrates a narrow eligibility window, not absolute UTC or proof
of the precise rolling failure. Host chrony reports PHC0, stratum 1, host
system time 0.000002456s slow and timedatectl NTP synchronized=yes. Guest
minus host brackets pre_sync [-381,-365], before [-382,-367], after
[-370,-348] ms. Android reports actual automatic time enabled and cached
network time sample (7 ms estimated uncertainty, unauthenticated SNTP),
2000 ms threshold for OS wall clock adjustment. Official help printed
the exact documented force_refresh option but exited 255; the first
preflight skipped refresh. No claim that OS corrected the device clock.
Neither the host clock nor cached SNTP is authorization for future quotes.

Original [artifact 18330975208](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52963361380/artifacts/18330975208)
ZIP SHA256 23cf33a7cd9a63e967e413ec1f549db87c9d8e0c3e0ea75d6f6d08dcb9e37df4,
independently downloaded, verified ZIP and saved unique Library checkpoint.

Next candidate reduces redundant work without weakening admission. The
same single implementation of the original capture predicate now has a
readiness-only form for callers needing just ready/reason. Actual analysis
and second validation still obtain full detached histories and quote copies;
risk still independently runs the exact same gate. Using actual frozen
cbf1e03 inputs (3836 verified records), local **CPython only** 150 full
capture median 6.8192 ms / sum 1046.112 ms versus gate-only median 0.0068 ms
/ sum 1.405 ms with exact equivalent ready/session/at/publish and full
copies still detached. Not Android/WASM performance or renewed online proof.
All original time, coherence, quote, risk, quota, immutable native receipt,
500ms rolling tick, 2000ms handoff, 8000ms decisions and 95s initial budget
unchanged. Exact dual synthetic +250ms trade remains denied until real wall
reaches T, not adjusted time. Native log records bounded step code, actual
Worker time and receipt delay, watermark caught_up/current, pending/required
refresh counts, and prepare/finalize outcomes including stale watermark.
No private reference profile, prices or ticket fields; log after controller
decision, not before acknowledgement. Missing/invalid diagnostic is rejected
as a serial receipt protocol error; its label never grants market readiness.
Preflight accepts canonical OS help with actual status 0 or 255 only and
explicit exact help line, not arbitrary text or alternate commands; no
manual setting, NTP server or correction. Actual clock and online evidence
must still be retested; core clock authority unchanged.

Local: 157/157 continuous original strategy/receipt checks, full dual
synthetic regressions (gate equivalence at each checkpoint and future exact
boundary), 24/24 pane protocol checks, 82 native controller/budget cases
and original native verification suite, 9/9 time command mock cases.
Exact raw initial pure CPython replay accepted, official device WASM build
and genuine online still pending. No strategy publication, no original
signer or handset or release acceptance.
Final local source contract: 26/26 mobile static checks passed.

### a4e8662 repeat future quote — actual stock network clock refresh not sufficient (22:33 JST)

See [original failure, independent conditional study and authorization-bound
proposal](clock-authority-study-20261231/README.md) and its machine-readable
result. APK/offline16/16 passed again; initial raw exact WASM replay rejected
MARKET_QUOTE_FUTURE (559 frozen frames, 611 trades; terminal569). Actual
official refresh returned true, local wall still about 0.71s behind the
host, reported Android threshold 2 seconds. No true calibrated time bound,
initial snapshot/recovery/current strategy or original signer. Stop blind
identical full online reruns. The conditional research never changes the
actual app's authority, raw source or safety gates. Explicit time-reference
architecture authorization requested; runtime design not yet implemented.
