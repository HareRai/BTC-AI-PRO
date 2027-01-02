# Backend exact volume recovery (development evidence)

This extends the native isolation work to the single original backend collector.
The gate denies live as soon as a forming-volume regression receipt exists.
The normalized coordinates (not rejected bar values) persist in the existing
SQLite collector state table, separate from generations. A malformed marker,
an overflow, or a persistence failure blocks live in the current process.
An affected period cannot satisfy pending reconciliation until a fresh exact
pair after the candle actually closes and the five-minute incident cooldown
is complete. The serial original Market client retains its pacing and limits.
One coordinate is rechecked per scheduler turn. Both independent exact-window
responses must agree, with post-close timing and correct identity. The original
archive dispute/revision check remains in force. The incident clears only for
the same connected generation and unchanged coordinate receipt, on successful
persistence; the normal current-period reconciliation is then still required.
No attempt is made to substitute this proof for the original same-session
strict long soak. Old forming OHLCV is never reused.

Local targeted synthetic test bodies: 18/18 run on actual Collector and Archive
source through a minimal fixture adapter, with mock storage/network.
This is not full pytest or actual SQLite. The bundled pure original strategy
regression remains 139/139. Complete CI and true online recovery remain required.
No claim that a storage failure can be made durable if the disk is itself
unavailable, nor that the old signing key is recoverable.

## Actual public regression after fence change

[Strict actual public soak FAILED](https://github.com/HareRai/BTC-AI-PRO/actions/runs/52588889216),
commit `33dc08438c8214c1a2575699cc71f3be897f0efb`, job 162724897442.
Preserved 7 original JSONL payloads in `fenced-strict-soak.jsonl`, SHA-256
`2ce3b3a5939181ba395b39081627cd8539ab4d144f1be3fa81d4e7dddbaf8918`.
The first session reached live at 1798569945925, then failed 1.265s later:
same WS 1m opening 1798569900000; 25.4576 at 1798569946880 to 25.4574 at
1798569947190 (310ms). At the next sample (1798570006925) the new session
had nine acknowledgments, 15 total rechecks, and state recovering, pending
1m, publication_ready false, one earlier assessment, no candidates,
no published tickets. The strict same-session assertion correctly failed.
The original test ended before the five-minute recovery window, so it
demonstrates guarding, NOT successful full recovery or continuous analysis.
Separate natural recovery probe requires a real natural fault, recorded
persistent fence, observed denial, exact recovery, new current session,
all six family assessments, and 60 seconds of additional same-session
telemetry. No natural fault is inconclusive, not a pass; this probe does
not replace strict 120-minute soak, device or release acceptance.
