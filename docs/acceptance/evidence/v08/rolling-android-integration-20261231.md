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
