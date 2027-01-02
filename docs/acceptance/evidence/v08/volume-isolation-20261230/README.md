# Stage 8 — exact 1m volume incident isolation (development evidence)

Baseline: `03d77330ab6ab9ea28abc862201356ee09f44eb0`.
[Strict actual public soak, FAILED](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52581337718),
job 162698751684. The 10 unchanged JSONL payloads are retained in
`previous-strict-soak.jsonl` (SHA-256 880d2c527043651c857bd8140a7e489c1cd4010bef30a53614ff944aed6c9f60).
Initial ready 1798567462093; failed at 1798567703093, after 281.027s total.
The first session stopped at 1798567669891 (207.798s after initial readiness):
1m open 1798567620000, WS previous value 9.5559 at 1798567669485,
WS current value 9.5557 at 1798567669891 (406ms). This is WS-to-WS
arrival evidence, not exchange ordering or an explanation of the cause.
A second connected generation does not satisfy the same-session soak.
Five assessments covered six families; zero candidates and publications.
No actual device inference from this backend run.

Android now keeps only bounded incident coordinates, immediately destroys the
faulted socket, persists an incident fence, and waits the existing 5/10/20
minute bounded reconnect schedule (maximum three attempts), respecting existing
quota/rate limits. No relaxation of the 95-second initial acquisition or
rolling deadlines. Every retry is a fresh connection and independent eight-period
double-read. Affected 1m coordinates in the working history must be verified
closed; coordinates strictly earlier than all verified working 1m inputs are
explicit exclusions, **not** evidence that such old candles were repaired.
Unknown/malformed/overflow incidents fail closed. No executable strategy path
is enabled by this change. Other period regressions remain terminal.

Local synthetic evidence:
- `synthetic-continuous.json`: 139/139 Python isolated original-engine checks,
  including 10 incident-related adversarial cases.
- `synthetic-pane.txt`: 14/14 bridge checks.
- `synthetic-mobile.txt`: 23/23 local closed-analysis source contract tests.
- `synthetic-native.txt`: native pure Java and isolated history guard, including
  17 exact incident fence assertions; no native Android device claimed.
- Actual Pyodide Worker integration test extended; must run on CI.
- The partial local snapshot lacks other app test dependencies and full Android
  toolchain; complete repository CI and actual Android runtime are still required.
- Real continuous phone acceptance, original strict soak, formal signing,
  same-signature upgrade and production acceptance remain open. No new APK,
  no deploy, no strategy publication, no new fees.
