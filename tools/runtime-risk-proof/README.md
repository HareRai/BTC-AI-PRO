# WebAssembly strategy and risk feasibility proof

**Not application runtime code and not live signal validation.** This proof
runs the existing six strategy families, risk calculation, independent
publication validator and lifecycle functions unchanged. Fixtures come only
from the pre-existing synthetic strategy test suite. No account, live market
connection, orders, storage publication or credential access is involved.

The Node/Pyodide experiment uses separately pinned Pyodide 314.0.8, whose
distribution provides Pydantic 2.12.5 and pydantic-core 2.41.5. The backend
uses Pydantic 2.14.4 and pydantic-core 2.50.5. This proves tested behavior,
not general version equivalence or mobile-runtime compatibility. This proof
does not change or authorize changing the backend dependency lock.

Run from a checkout:

1. Set up the repository's existing backend development environment.
2. From repository root, run
   `python tools/android-runtime-lab/pack.py backend /tmp/risk-subset.json`.
3. From backend/ with the locked environment, run
   `PYTHONPATH=.:tests python ../tools/runtime-risk-proof/prepare.py /tmp/risk-out /tmp/risk-subset.json`.
4. Copy `run.mjs` and `probe.py` into a fresh experiment directory; install
   exactly `pyodide@314.0.8` there (no lifecycle scripts); run
   `node run.mjs /tmp/risk-out`. Its normal package loader can acquire
   the pinned distribution wheels if necessary.

Initial isolated verification: 12 synthetic direction/strategy cases
matched all plan values and lifecycle outcomes, 216 risk/publication guard
rejections matched, and 434 profile validation cases matched. All tests
compare two executions of the same original functions on byte-for-byte
equivalent JSON inputs; they do not establish trading effectiveness.

Real phone snapshots currently prove only local eight-period K-line
analysis. Full continuous public WS state, synchronized closed candles,
verified funding/contract inputs, original risk and immutable ticket gates,
recovery/expiry behavior and version/dependency audit must be completed
before enabling a real strategy plan on an Android build.

## Live admission experiment (separate, not in APK)

`prepare_live.py` extracts the original public collector parsing and readiness
methods; `live_observation.py` attaches same-session confirmed REST pairs to
the original WS status. `live_check.py` and `run_live.mjs` compare 42 deterministic
host/WASM cases. The optional `live_public_probe.py` opens one bounded public
host connection, stopping on the first failed REST request. Neither the proof
nor the public probe publishes a strategy. See
[verification notes](../../docs/acceptance/evidence/v08/mobile-live-admission.md).

## Contract and funding input proof

`prepare_inputs.py` restores the original risk modules and extracts original
public field checks, `risk_inputs.py` verifies same-session contract and
funding observations and requires an explicitly validated profile.
`input_check.py` / `run_inputs.mjs` cover 29 simulated cases with host/WASM
parity. `public_inputs_probe.py` independently checks public endpoint shapes
and business codes (not a live admission proof). See
[verification notes](../../docs/acceptance/evidence/v08/mobile-risk-inputs.md).

## Shadow evaluation (no publication)

`shadow_eval.py` invokes the original Engine live branch on same-session
confirmed records, checks the original strategy admission and risk inputs,
and rechecks observations after computation. No strategy card is returned.
`shadow_check.py` / `run_shadow.mjs` compare nine simulated chain and race
scenarios. See [verification notes](../../docs/acceptance/evidence/v08/mobile-shadow-chain.md).

## Native journal and foreground transport prototype

The Android module now contains a not-yet-connected private SQLite journal,
cumulative Java publication gate, bounded raw WSS buffer and foreground-only
socket. No screen creates the classes. `check-native.sh` runs original
repository-to-Java gate parity and raw-buffer tests, plus original-schema host
SQLite transaction and restart checks. See [verification notes](../../docs/acceptance/evidence/v08/mobile-native-journal.md).

## Bundled private shadow worker

The foreground analysis view can explicitly select a saved local reference
draft for a single read-only frozen acquisition check. The separate module
Worker uses hash-verified Pyodide wheels and original risk functions. Nothing
is published; no direction/price/quantity/profile is returned to the display.
The base closed-bar view is isolated from optional worker startup failures.
See [verification notes](../../docs/acceptance/evidence/v08/mobile-risk-worker.md).

## Same-connection two-stage private rollback rehearsal

An explicitly selected local profile can keep the foreground native connection
alive during two-stage original strategy validation. Native accepts only a bounded,
single-use private result, checks the exact current capture revision, independently
checks cumulative limits, and exercises the private journal transaction with rollback.
No actual publication method is called by the pane. See
[verification notes](../../docs/acceptance/evidence/v08/mobile-two-phase-rehearsal.md).
