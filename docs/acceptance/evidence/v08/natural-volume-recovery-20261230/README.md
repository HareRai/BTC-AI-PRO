# Natural public volume recovery — one failed run and one passed run

This is separate from strict continuous 120-minute same-session acceptance,
and separate from actual Android handset, signing and deployment acceptance.
Neither run had an executable strategy candidate or published ticket.

| Evidence | First run | Second run |
| --- | --- | --- |
| GitHub Actions | [52626544976](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52626544976) | [52627314122](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52627314122) |
| Job | 162853992726 | 162858555179 |
| Commit | 18a5272087513401e9fd6ae1f63f08cc99120291 | bac1139540c0d9d6dd8265e10bec3dc77afb0c41 |
| Original JSONL records | 21 | 22 |
| Natural WS 1m cumulative volume decrease | 6.4541 → 6.4539 | 2.7296 → 2.7294 |
| Gap between suspect WS arrivals | 426 ms | 368 ms |
| Observed denied samples | 304 | 304 |
| Samples with no new socket in five-minute quiet interval | 300 | 300 |
| Time from fault receipt to recovered sample | 331.589 s | 339.585 s |
| Actual connected same-generation observation after recovery | 22.219 s before another fault | 60.011 s, all checks passed |
| Published tickets | 0 | 0 |
| Overall result | FAIL | PASS (targeted recovery only) |

Both runs persisted the affected coordinate and completed one exact closed-pair
recovery according to the original collector's guarded recovery count.
The record contains the proof outcome, not the two raw REST response bodies.
In the first run a second real WS rollback (1.1655 → 1.1653) interrupted the
mandatory post-recovery observation. It is not recategorized as a pass.

Second run: the new session 2 had 9/9 subscriptions and no pending periods,
8/8 actual period counters advancing, all six original strategy families
assessed (3 assessments each by the final sample), 16 total rechecks, no
disputed intervals and no candidate. At the final sample it was still
live; publication remained false. This establishes one actual end-to-end
backend recovery, not absence of future upstream anomalies.

Raw bounded JSONL records retained without dropping either run. See
`SHA256SUMS`. Both runs used actual public BingX data; the explicit reference
risk profile was a test fixture. No account, orders or production resources.

Exact latest functional baseline `bac1139` also passed
[full backend and Android CI](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52627322422)
and [AI safety](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52627322452).
The former had 109 Android JS tests, 24 native controller/budget checks,
15 bridge checks, actual bundled WASM rolling checks and ARM64 debug
compilation successful; backend coverage 95.46%. This is not actual phone
online acceptance or a signed deliverable.

Next: rerun the unchanged strict 120-minute same-session acceptance on the
same runtime sources (evidence-only descendant), preserve any failure,
and continue independent installed-Android and signing review. No gates,
risk settings, actual timeout or acceptance threshold changed.
