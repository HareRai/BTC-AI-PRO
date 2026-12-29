# Continuous strategy private SQLite rollback handoff

Base: 49131582cc912e112f4f7045c3c0d3e137ceeb4b. No actual strategy
publication, installation package, trade capability or journal commit.

The original strategy functions `admit`, `detect`, `choose`, `market_check`
and `publication` remain unchanged. Only the independently positive second
decision may contain a bounded private rollback envelope; denied, stale,
expired, absent or replayed decisions contain no ticket. The actual Worker
passes it only in the exact serial-native path. JavaScript keeps it in a
one-consume receipt (never rendered), and the trusted native owner independently
recomputes limits from the explicit current local profile and matches source,
symbol, price and market/decision time. Native clocks and exact acknowledgement
must still be current before opening SQLite, immediately before rollback, and
after rollback. No extension of the original 2s checkpoint, 8s decision
deadline, 10s quote expiry, or current-minute rule. The existing real-journal
write is invoked only with commit=false; the real publication method remains
disabled. The status can state rollback succeeded only if all checks remain
valid. No candidate fields, prices or strategy cards are exposed to the UI.

Local results:
- Python original-core protocol + two-stage checks: 129/129 (the positive
  envelope test explicitly substitutes a synthetic decision only to test the
  transport shape; the original no-candidate path is separately checked).
- Native pure Java and original full regression: exit 0; rolling transport
  37, controller/time guard 21, reconnect 25.
- Mobile closed-analysis tests 22/22; rolling bridge 12/12.
- Added actual Pyodide Worker positive-envelope regression, required in CI;
  its injected positive is synthetic protocol evidence, not a real signal.

True Android SQLite integration/new APK, sustained live strategy/lifecycle,
and true-device acceptance still pending. The original signing key is not
available in the current workspace; no claim of v16 coverage. Raw logs
are from deterministic local regression, not a phone or BingX long test.
