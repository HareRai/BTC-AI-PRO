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
