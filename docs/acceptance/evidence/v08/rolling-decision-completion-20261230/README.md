# Rolling decision completion is not a negative decision

The original worker intentionally omits `independent_candidate` when the
second checkpoint, history, risk, or calculation is incomplete. The serial
bridge previously collapsed that missing result into a Boolean false, which
the native controller interpreted as a completed observation. A failed first
preparation had a similar UI label. This defect can misreport strategy analysis
completion, even though real ticket publication is disabled.

The worker now explicitly distinguishes completed decision from no decision;
the bridge rejects absent/inconsistent completion evidence (incomplete cannot
be positive). The native controller has an explicit INCOMPLETE/WITHHELD/
CANDIDATE enum; only a completed decision with the original current native
acknowledgement and handoff can be called observed. Failed first or second
proof reports incomplete, not a no-signal result. A candidate still only
rehearses the original rollback transaction and is never rendered as a
strategy ticket. No market, risk, strategy, budget or deadline gate changes.

Local: 15/15 synthetic actual bridge source checks; 24/24 mobile source
contract tests; 24 controller/budget assertions (3 new); the existing full
pure native regression script exited 0. Actual bundled WASM integration
expectations updated for successful negative vs replayed finalization and
candidate; actual Android CI is required. No user APK, signature continuity,
actual phone current function or production acceptance is claimed.
